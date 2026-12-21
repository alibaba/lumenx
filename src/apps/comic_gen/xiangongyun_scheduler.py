"""Durable single-host H3 batch queue. Provider writes are never replayed."""
from contextlib import closing, contextmanager
from dataclasses import asdict
import hashlib
import json
import logging
import sqlite3
import threading
import time
from decimal import Decimal, InvalidOperation

from ...models.xiangongyun_manager import STOPPED_STATES, XiangongyunClient, XiangongyunManagerError
from ...models.xiangongyun import H3GenerationUncertain
from ...models.xiangongyun_comfyui import (
    ComfyH3Client, ComfyPending, ComfyTerminalError, PREFIX, batch_contract, formal_48g_instances,
    personal_formal_48g_datacenters, personal_formal_48g_enabled, personal_formal_48g_instance_allowed,
    pilot_instance, reference_bytes, reference_digest,
)

logger = logging.getLogger(__name__)
PUBLIC = ('batch_id', 'project_id', 'instance_id', 'frame_ids', 'task_ids', 'auto_shutdown',
          'status', 'current_step', 'release_status', 'completed_count', 'total_count', 'error',
          'warm_until', 'timings')
# Preinstalled H3 images can take far longer than the 300 s default to finish booting:
# the same-image instance measured about 1008 s from boot request to running on 2026-12-08.
COMFY_READY_TIMEOUT_SEC = 1800
RELEASEABLE_STATES = {'running', 'stopped', 'error', 'failed', 'aborted'}
DEFAULT_WARM_IDLE_SEC = 600
MAX_WARM_IDLE_SEC = 3600
WARM_STATUSES = {'warm', 'warm_reused'}
SETTLED_RELEASE_STATUSES = {'released', 'not_started'}
DEFAULT_INFERENCE_TIMEOUT_SEC = 1800
MAX_INFERENCE_TIMEOUT_SEC = 7200
ACTIVE_GENERATION_PHASES = {
    'admitting', 'admission_held', 'queued', 'booting', 'checking',
    'comfy_next', 'comfy_submitting', 'comfy_reading', 'generating',
}
MANUAL_RELEASE_STATUSES = {'warm', 'release_unconfirmed', 'release_failed'}


def warm_idle_sec(env):
    """Formal ComfyUI warm-hold duration in seconds; 0 disables warm reuse."""
    raw = env.get(PREFIX + 'WARM_IDLE_SEC') if env is not None else None
    if raw is None or str(raw).strip() == '':
        return DEFAULT_WARM_IDLE_SEC
    try:
        value = int(str(raw).strip())
    except (TypeError, ValueError):
        return 0
    return max(0, min(value, MAX_WARM_IDLE_SEC))


def inference_timeout_sec(env):
    """Per-task ComfyUI inference wait limit in seconds; 0 disables the timeout.

    Invalid values fall back to the safe default instead of silently disabling
    the timeout that protects against indefinite GPU billing.
    """
    raw = env.get(PREFIX + 'INFERENCE_TIMEOUT_SEC') if env is not None else None
    if raw is None or str(raw).strip() == '':
        return DEFAULT_INFERENCE_TIMEOUT_SEC
    try:
        value = int(str(raw).strip())
    except (TypeError, ValueError):
        return DEFAULT_INFERENCE_TIMEOUT_SEC
    if value <= 0:
        return 0
    return min(value, MAX_INFERENCE_TIMEOUT_SEC)


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def contract_key(contract, base):
    return digest({**asdict(contract), 'instance_ids': sorted(contract.instance_ids), 'base': base})


class H3QueueConflict(ValueError):
    pass


def batch_stage_timings(row):
    """Normalize durable phase timestamps; absent historical values stay unknown."""
    raw = row.get('timings') if isinstance(row, dict) else None
    timings = raw if isinstance(raw, dict) else {}

    def at(*keys):
        for key in keys:
            value = timings.get(key)
            if type(value) in (int, float) and value >= 0 and value != float('inf'):
                return value
        return None

    released = at('released')
    if released is None and row.get('release_status') == 'released':
        released = at('done')
    return {
        'queued_at': at('queued', 'admission_held', 'admitting'),
        'started_at': at('booting'),
        'inference_at': at('comfy_submitting', 'comfy_reading', 'generating'),
        'validated_at': at('result_validated'),
        'release_started_at': at('release_started', 'releasing', 'observing_release'),
        'released_at': released,
    }


def batch_generation_state(row):
    status = row.get('status')
    phase = row.get('phase')
    if status == 'completed':
        return 'completed'
    if phase == 'uncertain':
        return 'uncertain'
    if status in {'failed', 'cancelled'}:
        return 'failed'
    if phase in {'queued', 'admission_held'}:
        return 'queued'
    if phase in {'booting', 'checking'}:
        return 'starting'
    if phase in {'comfy_submitting', 'comfy_reading', 'generating'}:
        return 'inference'
    if phase == 'comfy_next':
        return 'validating' if (row.get('completed_count') or 0) > 0 else 'starting'
    if phase in {'releasing', 'observing_release'}:
        return 'validating'
    return 'unknown'


def batch_task_view(row, *, listed_in_active=False):
    """Safe project task projection with generation and release kept separate."""
    batch = {key: row.get(key) for key in PUBLIC}
    if row.get('client_request_id') is not None:
        batch['client_request_id'] = row.get('client_request_id')
    elif row.get('formal_48g') and row.get('key') is not None:
        batch['client_request_id'] = row.get('key')
    phase = row.get('phase')
    release_status = row.get('release_status')
    settled = release_status in SETTLED_RELEASE_STATUSES
    batch.update(
        phase=phase,
        generation_state=batch_generation_state(row),
        generation_completed=row.get('status') == 'completed',
        release_settled=settled,
        in_flight=phase != 'done' or not settled,
        listed_in_active=bool(listed_in_active),
        stage_timings=batch_stage_timings(row),
    )
    return batch


class H3Queue:
    def __init__(self, path, *, admission_only=False):
        self.path = path
        self.admission_only = admission_only
        self.lock = threading.RLock()
        self.staging_dispatch_lock = threading.Lock()
        self.stop = threading.Event()
        self.thread = None
        with self.db() as db:
            db.execute('CREATE TABLE IF NOT EXISTS batches (id TEXT PRIMARY KEY, payload TEXT NOT NULL)')
            db.execute('CREATE TABLE IF NOT EXISTS provisions (id TEXT PRIMARY KEY, payload TEXT NOT NULL)')

    @contextmanager
    def db(self):
        with closing(sqlite3.connect(self.path, timeout=10)) as db, db:
            db.execute('BEGIN IMMEDIATE')
            yield db

    @staticmethod
    def rows(db):
        return [json.loads(row[0]) for row in db.execute('SELECT payload FROM batches ORDER BY rowid')]

    @staticmethod
    def put(db, row):
        db.execute('INSERT INTO batches VALUES (?, ?) ON CONFLICT(id) DO UPDATE SET payload=excluded.payload',
                   (row['batch_id'], json.dumps(row)))

    @staticmethod
    def public(row):
        return {k: row.get(k) for k in PUBLIC} if row else None

    def get(self, batch_id):
        with self.db() as db:
            row = db.execute('SELECT payload FROM batches WHERE id=?', (batch_id,)).fetchone()
            return json.loads(row[0]) if row else None

    def active(self, project, actor=None):
        with self.db() as db:
            rows = [r for r in self.rows(db) if r['project_id'] == project and r['phase'] != 'admitting'
                    and (not r.get('formal_48g') or r['actor'] == actor)]
        row = next((r for r in rows if r['phase'] != 'done'), rows[-1] if rows else None)
        return self.formal_receipt(row) if row and row.get('formal_48g') else self.public(row)

    @staticmethod
    def paid_batch_blocks(row):
        return row['phase'] != 'done' or bool(row.get('formal_48g') and H3Queue.staging_blocks_admission(row))

    def formal_receipt(self, row):
        return {**self.public(row), 'client_request_id': row['key']}

    def active_batches(self, project, actor=None, *, personal_only=False):
        """Return in-flight/unsettled batches plus the latest receipt for UI recovery."""
        with self.db() as db:
            rows = self.rows(db)
        owned = [row for row in rows if row['project_id'] == project and row['phase'] != 'admitting'
                 and (not row.get('formal_48g') or row['actor'] == actor)
                 and (not personal_only or (row.get('formal_48g') and row.get('personal_formal_48g')))]
        relevant = [row for row in owned if row['phase'] != 'done'
                    or (row.get('formal_48g') and row.get('release_status') not in SETTLED_RELEASE_STATUSES)]
        if owned and (not relevant or relevant[-1]['batch_id'] != owned[-1]['batch_id']):
            relevant.append(owned[-1])
        return [self.formal_receipt(row) if row.get('formal_48g') else self.public(row)
                for row in relevant]

    def project_batch_rows(self, project, actor=None, *, limit=50):
        """Recent non-admitting batch rows readable for one project and account scope."""
        with self.db() as db:
            rows = self.rows(db)
        owned = []
        for row in rows:
            if row.get('project_id') != project or row.get('phase') == 'admitting':
                continue
            if row.get('formal_48g'):
                if actor is None or row.get('actor') != actor:
                    continue
            elif actor is not None:
                continue
            owned.append(row)
        try:
            limit = max(1, int(limit))
        except (TypeError, ValueError):
            limit = 50
        return list(reversed(owned[-limit:]))

    def formal_snapshot(self, project, actor, *, personal_only=False):
        with self.db() as db:
            rows = self.rows(db)
        owned = [row for row in rows if row.get('formal_48g') and row['phase'] != 'admitting'
                 and (row['project_id'], row['actor']) == (project, actor)
                 and (not personal_only or row.get('personal_formal_48g'))]
        relevant = [row for row in owned if row['phase'] != 'done'
                    or row.get('release_status') not in SETTLED_RELEASE_STATUSES]
        if owned and (not relevant or relevant[-1]['batch_id'] != owned[-1]['batch_id']):
            relevant.append(owned[-1])
        batches = [self.formal_receipt(row) for row in relevant]
        return (batches[-1] if batches else None,
                any(self.paid_batch_blocks(row) for row in rows),
                batches)

    def formal_status(self, project, actor, *, personal_only=False):
        latest, blocked, _ = self.formal_snapshot(project, actor, personal_only=personal_only)
        return latest, blocked

    @staticmethod
    def _formal_instance_matches(row, instance_id):
        return instance_id is not None and instance_id in {row.get('instance_id'), row.get('requested_instance')}

    @staticmethod
    def _formal_warm_reusable(row, actor, credential):
        return (row.get('formal_48g') and row.get('release_status') == 'warm'
                and row.get('actor') == actor and row.get('credential') == credential)

    @classmethod
    def _formal_instance_available(cls, rows, instance_id, actor, credential, *, exclude_batch=None):
        for old in rows:
            if old.get('batch_id') == exclude_batch or not old.get('formal_48g'):
                continue
            if not cls._formal_instance_matches(old, instance_id):
                continue
            if cls.paid_batch_blocks(old):
                return False
            if old.get('release_status') == 'warm' and not cls._formal_warm_reusable(old, actor, credential):
                return False
        return True

    @classmethod
    def _available_formal_instances(cls, rows, instances, actor, credential):
        reusable, ready = [], []
        for instance_id in instances:
            if not cls._formal_instance_available(rows, instance_id, actor, credential):
                continue
            warm = any(old.get('formal_48g') and old.get('release_status') == 'warm'
                       and cls._formal_instance_matches(old, instance_id)
                       and cls._formal_warm_reusable(old, actor, credential) for old in rows)
            (reusable if warm else ready).append(instance_id)
        return tuple(reusable + ready)

    def formal_admission_blocker(self, *, actor, credential, personal=False, instances=None,
                                 requested_instance=None, limit=1):
        with self.db() as db:
            rows = self.rows(db)
        return self._formal_admission_blocker(rows, actor=actor, credential=credential, personal=personal,
                                              instances=instances, requested_instance=requested_instance, limit=limit)

    @classmethod
    def _formal_admission_blocker(cls, rows, *, actor, credential, personal=False, instances=None,
                                  requested_instance=None, limit=1):
        limit = max(1, int(limit or 1))
        active_formal = [old for old in rows if old.get('formal_48g') and cls.paid_batch_blocks(old)]
        if len(active_formal) >= limit:
            if limit <= 1:
                return 'H3 原批次尚未终结并确认释放'
            return 'H3 48G 并发批次已满，请等待在途批次完成或释放'
        if any(not old.get('formal_48g') and cls.paid_batch_blocks(old) for old in rows):
            return '当前已有在途仙宫云批次'
        if requested_instance is not None:
            if not cls._formal_instance_available(rows, requested_instance, actor, credential):
                return ('H3 原批次尚未终结并确认释放' if limit <= 1
                        else '该 H3 48G 实例已有在途任务或待核验释放')
        elif instances:
            if not cls._available_formal_instances(rows, tuple(instances), actor, credential):
                return ('H3 原批次尚未终结并确认释放' if limit <= 1
                        else 'H3 48G 实例池已满，请等待在途批次完成或释放')
        return None

    def formal_available_instances(self, actor, credential, instances):
        with self.db() as db:
            rows = self.rows(db)
        return self._available_formal_instances(rows, tuple(instances), actor, credential)

    def formal_instance_available(self, actor, credential, instance_id):
        with self.db() as db:
            rows = self.rows(db)
        return self._formal_instance_available(rows, instance_id, actor, credential)

    @staticmethod
    def _provision_row(db, key):
        row = db.execute('SELECT payload FROM provisions WHERE id=?', (key,)).fetchone()
        return json.loads(row[0]) if row else None

    def provision_get(self, key):
        with self.db() as db:
            return self._provision_row(db, key)

    def provision_claim(self, key, fingerprint, name):
        with self.lock, self.db() as db:
            row = self._provision_row(db, key)
            if row:
                if row.get('fingerprint') != fingerprint:
                    raise H3QueueConflict('实例创建请求与原请求不一致')
                return row, False
            row = {'key': key, 'fingerprint': fingerprint, 'name': name,
                   'status': 'creating', 'created_at': time.time()}
            db.execute('INSERT INTO provisions VALUES (?, ?)', (key, json.dumps(row)))
            return row, True

    def provision_update(self, key, **fields):
        with self.lock, self.db() as db:
            row = self._provision_row(db, key)
            if row is None:
                raise KeyError(key)
            row.update(fields)
            row['updated_at'] = time.time()
            db.execute('UPDATE provisions SET payload=? WHERE id=?', (json.dumps(row), key))
            return row

    def formal_replay(self, project, actor, key, fingerprint):
        if not actor or not key:
            return None
        with self.lock, self.db() as db:
            for row in self.rows(db):
                if row.get('formal_48g') and (row['project_id'], row['actor'], row['key']) == (project, actor, key):
                    if row['fingerprint'] != fingerprint or row['phase'] == 'admitting':
                        raise H3QueueConflict('提交内容冲突或接纳结果待确认')
                    return row
        return None

    @staticmethod
    def staging_blocks_admission(row):
        settled = SETTLED_RELEASE_STATUSES
        if row.get('formal_48g') and not row.get('admission_only'):
            settled = settled | WARM_STATUSES
        return row['phase'] != 'done' or row.get('release_status') not in settled

    def staging_status(self, project, actor):
        with self.db() as db:
            rows = self.rows(db)
        owned = [row for row in rows if row['project_id'] == project and row['actor'] == actor
                 and row.get('admission_only') and row['phase'] != 'admitting']
        latest = {**self.public(owned[-1]), 'client_request_id': owned[-1]['key']} if owned else None
        return latest, any(self.staging_blocks_admission(row) for row in rows)

    @staticmethod
    def _timings(row, phase):
        timings = dict(row.get('timings') or {})
        timings.setdefault(phase, time.time())
        return timings

    @staticmethod
    def _extra_timings(row, *keys, phase=None):
        timings = dict(row.get('timings') or {})
        now = time.time()
        if phase is not None:
            timings.setdefault(phase, now)
        for key in keys:
            timings.setdefault(key, now)
        return timings

    def update(self, row, **fields):
        new_phase = fields.get('phase')
        if new_phase is not None and new_phase != row.get('phase') and 'timings' not in fields:
            fields['timings'] = self._timings(row, new_phase)
        with self.db() as db:
            self.put(db, {**row, **fields})
        row.update(fields)

    @staticmethod
    def _money(value):
        try:
            amount = Decimal(str(value))
        except (InvalidOperation, TypeError, ValueError):
            return None
        return amount if amount.is_finite() and amount >= 0 else None

    def admit(self, row, commit, preflight=None, budget_check=None):
        staging = bool(row.get('admission_only'))
        if staging != self.admission_only:
            raise H3QueueConflict('批次与队列的执行模式不匹配')
        row.setdefault('created_at', time.time())
        row.setdefault('timings', {'admitting': row['created_at']})
        # The Studio directory writer lock excludes other app processes. This
        # lock serializes app requests with admission repair in the worker.
        with self.lock:
            with self.db() as db:
                rows = self.rows(db)
                occupied = False
                formal_occupied = False
                project_occupied = False
                project_overlap = False
                formal_concurrent = bool(row.get('formal_48g')
                                         and int(row.get('formal_concurrency_limit') or 1) > 1)
                for old in rows:
                    if staging and self.staging_blocks_admission(old):
                        # Check this after replay so polling or duplicate submission can recover the original receipt.
                        occupied = True
                    if old['project_id'] != row['project_id']:
                        continue
                    if old['actor'] == row['actor'] and old['key'] == row['key']:
                        if old['fingerprint'] != row['fingerprint'] or old['phase'] == 'admitting':
                            raise H3QueueConflict('提交内容冲突或接纳结果待确认')
                        return old
                    if row.get('pilot') and old.get('pilot'):
                        raise H3QueueConflict('该灰度项目已接纳一次测试')
                    if not staging:
                        if formal_concurrent and old.get('formal_48g'):
                            # Same-project concurrent formal batches are allowed on distinct
                            # instances, unless they target an overlapping shot still in flight.
                            if (self.paid_batch_blocks(old)
                                    and set(old.get('frame_ids') or ()) & set(row.get('frame_ids') or ())):
                                project_overlap = True
                        elif old['phase'] != 'done':
                            project_occupied = True
                if row.get('formal_48g'):
                    limit = int(row.get('formal_concurrency_limit') or 1)
                    if row.get('personal_formal_48g'):
                        blocker = self._formal_admission_blocker(
                            rows, actor=row.get('actor'), credential=row.get('credential'), personal=True,
                            requested_instance=row.get('requested_instance'), limit=limit)
                    else:
                        requested = row.get('requested_instance')
                        pool = tuple(row.get('formal_pool') or ([requested] if requested else ()))
                        if requested is None and pool:
                            available = self._available_formal_instances(
                                rows, pool, row.get('actor'), row.get('credential'))
                            if available:
                                requested = available[0]
                                row['requested_instance'] = requested
                        blocker = self._formal_admission_blocker(
                            rows, actor=row.get('actor'), credential=row.get('credential'),
                            instances=pool, requested_instance=requested, limit=limit)
                    if blocker:
                        raise H3QueueConflict(blocker)
                else:
                    formal_occupied = any(
                        (old.get('formal_48g') and self.paid_batch_blocks(old))
                        or (old.get('formal_48g') and old.get('release_status') == 'warm'
                            and (old.get('instance_id') != row.get('requested_instance')
                                 or old.get('actor') != row.get('actor')
                                 or old.get('credential') != row.get('credential')))
                        for old in rows)
                    if formal_occupied:
                        raise H3QueueConflict('H3 原批次尚未终结并确认释放')
                if project_overlap:
                    raise H3QueueConflict('所选分镜已在其他在途 H3 批次中，请等待该批次结束或改选其他分镜')
                if project_occupied:
                    raise H3QueueConflict('当前项目已有待处理或待核验的仙宫云批次')
                if occupied:
                    raise H3QueueConflict('预发布原批次尚未终结并确认释放')
                if preflight is not None:
                    preflight()
                if budget_check is not None:
                    budget_check(row, self.rows(db))
                self.put(db, row)
            commit()
            self.update(row, phase='admission_held' if staging else 'queued')
            return row

    def formal_release_required(self, instance, *, project_id=None, actor=None, credential=None, batch_id=None):
        """Whether a manual shutdown must use the formal 48G release contract."""
        with self.db() as db:
            rows = self.rows(db)
        for row in rows:
            if batch_id is not None:
                if row['batch_id'] == batch_id:
                    return bool(row.get('formal_48g'))
                continue
            if not row.get('formal_48g') or row.get('instance_id') != instance:
                continue
            if project_id is not None and row['project_id'] != project_id:
                continue
            if actor is not None and row.get('actor') != actor:
                continue
            if credential is not None and row.get('credential') != credential:
                continue
            return True
        return False

    def manual_release(self, instance, action, *, allow_unsettled=False, project_id=None,
                       actor=None, credential=None, batch_id=None):
        """Send one explicit user-requested release for an instance.

        The default strict path preserves legacy behavior. ``allow_unsettled``
        enables explicit manual release for terminal formal batches whose
        automatic release failed or is unconfirmed, and for warm batches.
        """
        if allow_unsettled:
            with self.db() as db:
                rows = self.rows(db)
            formal_mentioned = any(
                r.get('formal_48g') and (r.get('instance_id') == instance
                                         or r.get('requested_instance') == instance)
                for r in rows)
            if formal_mentioned:
                return self._manual_formal_release(
                    instance, action, project_id=project_id, actor=actor, credential=credential,
                    batch_id=batch_id)
        with self.lock:
            with self.db() as db:
                rows = self.rows(db)
                if any(self.paid_batch_blocks(r) and (r.get('instance_id') == instance or
                       (r.get('formal_48g') and r.get('requested_instance') == instance)) for r in rows):
                    raise H3QueueConflict('该实例已分配给调度任务或释放状态待核验')
                warm = [r['batch_id'] for r in rows if r.get('formal_48g')
                        and r.get('release_status') == 'warm' and r.get('instance_id') == instance]
        result = action()
        if warm and isinstance(result, dict) and result.get('success') is True:
            with self.lock, self.db() as db:
                for row in self.rows(db):
                    if row['batch_id'] in warm and row.get('release_status') == 'warm':
                        row.update(phase='observing_release', release_status='release_requested', warm_until=None,
                                   current_step='等待仙宫云确认释放',
                                   timings=self._extra_timings(row, 'release_started', phase='observing_release'))
                        self.put(db, row)
        return result

    def _manual_formal_release(self, instance, action, *, project_id=None, actor=None,
                               credential=None, batch_id=None):
        with self.lock, self.db() as db:
            rows = self.rows(db)
            active = [
                r for r in rows
                if (r.get('instance_id') == instance
                    or (r.get('formal_48g') and r.get('requested_instance') == instance))
                and r.get('phase') in ACTIVE_GENERATION_PHASES
            ]
            if active:
                raise H3QueueConflict('该实例仍有在途调度任务，不能人工释放')
            pending_release = [
                r for r in rows
                if r.get('instance_id') == instance and r.get('phase') == 'observing_release'
                and r.get('release_status') not in MANUAL_RELEASE_STATUSES
            ]
            if pending_release:
                raise H3QueueConflict('该实例释放状态待核验，请稍后刷新')
            matches = []
            for row in rows:
                if row.get('instance_id') != instance:
                    continue
                if batch_id is not None:
                    if row['batch_id'] != batch_id:
                        continue
                else:
                    if project_id is not None and row['project_id'] != project_id:
                        continue
                    if actor is not None and row.get('actor') != actor:
                        continue
                    if credential is not None and row.get('credential') != credential:
                        continue
                if not row.get('formal_48g'):
                    continue
                if batch_id is not None:
                    if project_id is not None and row['project_id'] != project_id:
                        raise H3QueueConflict('批次不属于当前项目')
                    if actor is not None and row.get('actor') != actor:
                        raise H3QueueConflict('无权释放该实例')
                    if credential is not None and row.get('credential') != credential:
                        raise H3QueueConflict('原账号管理凭证已变更，无法释放该实例')
                matches.append(row)
            if not matches:
                raise H3QueueConflict('批次不存在或不属于当前项目')
            targets = [
                row for row in matches
                if row.get('release_status') in MANUAL_RELEASE_STATUSES
                and row.get('phase') in {'done', 'uncertain', 'observing_release'}
            ]
            if not targets:
                statuses = {row.get('release_status') for row in matches}
                if statuses & {'released', 'not_started', 'warm_reused'}:
                    raise H3QueueConflict('该实例已释放或未启动，无需人工释放')
                raise H3QueueConflict('该实例释放状态待核验，请稍后刷新')
            target_ids = set()
            for row in targets:
                row.update(phase='observing_release', release_status='release_unconfirmed', warm_until=None,
                           current_step='正在人工释放 GPU',
                           timings=self._extra_timings(row, 'release_started', phase='observing_release'))
                self.put(db, row)
                target_ids.add(row['batch_id'])
        try:
            result = action()
        except Exception:
            with self.lock, self.db() as db:
                for row in self.rows(db):
                    if row['batch_id'] in target_ids:
                        row.update(release_status='release_unconfirmed',
                                   current_step='人工释放请求结果未确认，未自动重试')
                        self.put(db, row)
            raise
        success = isinstance(result, dict) and result.get('success') is True
        with self.lock, self.db() as db:
            for row in self.rows(db):
                if row['batch_id'] in target_ids:
                    if success:
                        row.update(release_status='release_requested', current_step='等待仙宫云确认释放')
                    else:
                        row.update(release_status='release_failed',
                                   current_step='人工释放请求未获受理，未自动重试')
                    self.put(db, row)
        return result

    def task_ids(self):
        with self.db() as db:
            return {task for r in self.rows(db) if r['phase'] != 'done' for task in r['task_ids']}

    def start(self, pipeline, resolve):
        if self.admission_only:
            raise RuntimeError("Admission-only H3 queues cannot start a worker")
        self._start(lambda: self.tick(pipeline, resolve))

    def start_staging(self, pipeline, resolve, *, provider_factory, comfy_factory):
        if not self.admission_only or not callable(provider_factory) or not callable(comfy_factory):
            raise ValueError('Staging dispatch requires an isolated queue and explicit adapters')
        self._start(lambda: self.tick_staging(pipeline, resolve, provider_factory=provider_factory,
                                             comfy_factory=comfy_factory), interval=1)

    def _start(self, tick, *, interval=5):
        def loop():
            while not self.stop.is_set():
                try:
                    tick()
                except Exception:
                    logger.exception('H3 scheduler tick failed')
                self.stop.wait(interval)
        self.thread = threading.Thread(target=loop, daemon=True, name='studio-h3-scheduler')
        self.thread.start()

    def tick_staging(self, pipeline, resolve, *, provider_factory, comfy_factory):
        # Staging has no default provider constructors.
        if not self.admission_only or not callable(provider_factory) or not callable(comfy_factory):
            raise ValueError('Staging dispatch requires an isolated queue and explicit adapters')
        with self.staging_dispatch_lock:
            self._tick(pipeline, resolve, staging_adapters=(provider_factory, comfy_factory))

    def tick(self, pipeline, resolve):
        self._tick(pipeline, resolve)

    def _tick(self, pipeline, resolve, *, staging_adapters=None):
        with self.lock, self.db() as db:
            rows = self.rows(db)
        for row in rows:
            if self.stop.is_set():
                break
            phase = row['phase']
            if phase == 'done':
                if row.get('formal_48g') and row.get('release_status') == 'warm':
                    self.tick_warm(row, resolve)
                continue
            if phase == 'admitting':
                with self.lock:
                    row = self.get(row['batch_id'])
                    if not row or row['phase'] != 'admitting':
                        continue
                    try:
                        project = pipeline.read_committed_script(row['project_id'])
                    except ValueError:
                        project = None
                    ids = {t.id for t in project.video_tasks} if project else set()
                    if all(t in ids for t in row['task_ids']):
                        self.update(row, phase='admission_held' if row.get('admission_only') else 'queued')
                    elif not ids.intersection(row['task_ids']):
                        with self.db() as db:
                            db.execute('DELETE FROM batches WHERE id=?', (row['batch_id'],))
                    else:
                        self.update(row, phase='uncertain', status='failed', error='批次接纳记录不完整，需核验')
                continue
            staging = bool(row.get('admission_only'))
            formal = bool(row.get('formal_48g'))
            if staging != bool(staging_adapters) or (self.admission_only and not staging) or phase == 'uncertain':
                continue
            if phase == 'admission_held':
                if not staging:
                    continue
                phase = 'queued'
            if phase in {'generating', 'comfy_submitting'}:
                pipeline.mark_h3_task_uncertain(row['project_id'], row.get('current_task'))
                self.update(row, phase='uncertain', status='failed', release_status='release_unconfirmed',
                            error='执行中断，需核验原实例与任务；不会自动重发')
                continue
            if (formal and phase in {'checking', 'releasing', 'observing_release'}
                    and not (phase == 'checking' and row.get('formal_concurrent'))):
                try:
                    token, env = resolve(row)
                    base = env.get('XIANGONGYUN_OPEN_API_BASE')
                    authorized = token and digest(token) == row['credential'] and base == row.get('management_base')
                except Exception:
                    authorized = False
                if authorized:
                    client = XiangongyunClient(token, **({'open_api_base': base} if base else {}))
                    if phase == 'checking':
                        self.fail_unstarted(pipeline, row, client, '推理就绪检查中断；未提交生成')
                    else:
                        self.observe_release(row, client)
                else:
                    self.update(row, current_step='等待核验原实例管理凭证')
                continue
            try:
                token, env = resolve(row)
                base = env.get('XIANGONGYUN_OPEN_API_BASE')
                protocol = row.get('protocol', 'legacy')
                _, contract = batch_contract(env, protocol, selected=protocol if row.get('pilot') or row.get('platform_scoped') else None)
                if formal and phase == 'queued' and not self.formal_binding_active(env, row):
                    raise ValueError('H3 48G 正式入口已停接或绑定已变更')
                if row.get('pilot') and phase == 'queued' and pilot_instance(env, row['actor'], row['project_id']) != row['requested_instance']:
                    raise ValueError('灰度已停止或配置有变化')
                if row.get('pilot_48g') and phase == 'queued' and (
                        env.get(PREFIX + 'PILOT_48G_ENABLED') != '1' or
                        env.get(PREFIX + 'PILOT_15S_ENABLED') != '1' or
                        row['frame_ids'] != [env.get(PREFIX + 'PILOT_15S_FRAME')] or
                        list(row['references'].values()) != [[env.get(PREFIX + 'PILOT_15S_REFERENCE_SHA256')]]):
                    raise ValueError('48 GB 测试授权已停止或绑定有变化')
                if staging and phase == 'queued':
                    prefix = PREFIX + 'STAGING_'
                    if (env.get(prefix + 'ACTOR'), env.get(prefix + 'PROJECT'), env.get(prefix + 'INSTANCE')) != (
                            row['actor'], row['project_id'], row['requested_instance']):
                        raise ValueError('预发布绑定已变更')
                allowed = bool(token and digest(token) == row['credential'] and contract_key(contract, base) == row['contract'])
            except Exception:
                allowed = False
            if not allowed:
                if phase == 'checking' and formal and row.get('formal_concurrent'):
                    self.update(row, current_step='等待核验原实例管理凭证')
                    continue
                if phase != 'queued':
                    self.update(row, phase='uncertain', release_status='release_unconfirmed', error='凭证或原生合同已变更')
                else:
                    self.fail(pipeline, row, '仙宫云凭证、项目权限或原生合同已变更')
                continue
            if staging:
                provider_factory, comfy_factory = staging_adapters
                client = provider_factory(token)
            else:
                client = XiangongyunClient(token, **({'open_api_base': base} if base else {}))
                comfy_factory = ComfyH3Client
            if phase == 'checking' and formal and row.get('formal_concurrent'):
                self.check_formal_ready(pipeline, row, contract, client, comfy_factory,
                                        admission_active=lambda: self.formal_dispatch_allowed(resolve, row))
                continue
            if phase in {'comfy_reading', 'comfy_next'}:
                if phase == 'comfy_reading':
                    self.ensure_inference_deadline(row)
                instance = client.get_instance(row['instance_id']) or {}
                if formal:
                    ready = self.formal_running(client, contract, row['instance_id'], instance,
                                                datacenter_id=row.get('datacenter_id', 1))
                    if phase == 'comfy_next' and (not ready or not self.formal_binding_active(env, row)):
                        if row['completed_count'] == len(row['task_ids']):
                            self.finish(row, client, 'completed', None)
                        else:
                            self.fail_unstarted(pipeline, row, client, '48G 正式授权或实际实例状态已变化；未提交生成')
                        continue
                else:
                    ready = contract.accepts(instance) and instance.get('status') == 'running'
                if ready:
                    try:
                        self.run_comfy(pipeline, row, contract, client, contract.endpoint(row['instance_id']),
                                       comfy_factory=comfy_factory,
                                       admission_active=(lambda: self.formal_dispatch_allowed(resolve, row)) if formal else None)
                    except Exception:
                        current = self.get(row['batch_id'])
                        if (current and current.get('phase') == 'comfy_reading'
                                and self.inference_timed_out(current)):
                            self.fail_inference_timeout(pipeline, current, client)
                            continue
                        raise
                    current = self.get(row['batch_id'])
                    if (current and current.get('phase') == 'comfy_reading'
                            and self.inference_timed_out(current)):
                        self.fail_inference_timeout(pipeline, current, client)
                else:
                    if phase == 'comfy_reading' and self.inference_timed_out(row):
                        self.fail_inference_timeout(pipeline, row, client)
                    else:
                        self.update(row, current_step='等待原 H3 实例状态核验')
                continue
            if phase == 'booting':
                # The request may have reached the provider. Observe only; a
                # stopped snapshot alone cannot disprove an in-flight boot.
                try:
                    instance = client.get_instance(row['instance_id']) or {}
                except Exception:
                    instance = {}
                observed = instance.get('status') if contract.accepts(instance) else None
                self.update(row, status='failed', release_status='release_unconfirmed',
                            error='开机归属待核验；未提交生成' + ('（已观察到运行）' if observed == 'running' else ''))
                continue
            if phase == 'checking':
                self.fail_unstarted(pipeline, row, client, '推理就绪检查中断；未提交生成')
                continue
            if phase in {'releasing', 'observing_release'}:
                self.observe_release(row, client)
                continue
            if formal:
                if row.get('formal_concurrent'):
                    with self.lock, self.db() as db:
                        rows = self.rows(db)
                        occupied = any(r['batch_id'] != row['batch_id'] and (
                            (self.paid_batch_blocks(r) and self._formal_instance_matches(r, row['requested_instance']))
                            or (r.get('formal_48g') and r.get('release_status') == 'warm'
                                and self._formal_instance_matches(r, row['requested_instance'])
                                and not self._formal_warm_reusable(r, row.get('actor'), row.get('credential'))))
                            for r in rows)
                        if not occupied and row.get('requested_instance'):
                            row.update(instance_id=row['requested_instance'], phase='booting', status='booting',
                                       current_step='正在检查 H3 48G 实例状态（冷启动可能需要数分钟）',
                                       release_status='pending', timings=self._timings(row, 'booting'))
                            self.put(db, row)
                    if occupied or not row.get('requested_instance'):
                        self.fail(pipeline, row, '该 H3 48G 实例已有在途任务')
                    else:
                        self.run(pipeline, row, token, contract, client, comfy_factory=comfy_factory,
                                 admission_active=lambda: self.formal_dispatch_allowed(resolve, row),
                                 nonblocking=True)
                    continue
                with self.lock, self.db() as db:
                    occupied = any(r['batch_id'] != row['batch_id'] and self.paid_batch_blocks(r)
                                   for r in self.rows(db))
                    if not occupied:
                        row.update(instance_id=row['requested_instance'], phase='booting', status='booting',
                                   current_step='正在检查 H3 48G 实例状态（冷启动可能需要数分钟）',
                                   release_status='pending', timings=self._timings(row, 'booting'))
                        self.put(db, row)
                if occupied:
                    self.fail(pipeline, row, '已有在途 H3 批次')
                else:
                    self.run(pipeline, row, token, contract, client, comfy_factory=comfy_factory,
                             admission_active=lambda: self.formal_dispatch_allowed(resolve, row))
                continue
            if row.get('pilot') or staging:
                try:
                    instance = client.get_instance(row['requested_instance']) or {}
                    reason = self.pilot_blocker(client, contract, row['requested_instance'], instance,
                                                trial_48g=bool(row.get('pilot_48g')))
                    if not reason and client.get_balance() <= 0:
                        reason = '仙宫云余额不足'
                except Exception:
                    reason = '灰度算力预检未通过'
                if reason:
                    self.fail(pipeline, row, reason)
                    continue
                with self.lock, self.db() as db:
                    occupied = any(r['batch_id'] != row['batch_id'] and r.get('instance_id') == row['requested_instance']
                                   and r['phase'] != 'done' for r in self.rows(db))
                    if not occupied:
                        row.update(instance_id=row['requested_instance'], phase='booting', status='booting',
                                   current_step='正在启动指定的 H3 灰度实例', release_status='pending',
                                   timings=self._timings(row, 'booting'))
                        self.put(db, row)
                if occupied:
                    self.fail(pipeline, row, '灰度实例已有在途任务')
                else:
                    self.run(pipeline, row, token, contract, client, comfy_factory=comfy_factory)
                continue
            try:
                if client.get_balance() <= 0:
                    self.fail(pipeline, row, '仙宫云余额不足')
                    continue
                candidates = [i for i in client.list_instances() if contract.accepts(i)
                              and (not row['requested_instance'] or i['id'] == row['requested_instance'])
                              and str(i.get('status', '')).lower() in STOPPED_STATES]
                for instance in candidates:
                    if not client.has_available_gpu_for_instance(instance):
                        continue
                    with self.lock, self.db() as db:
                        if any(r.get('instance_id') == instance['id'] and r['phase'] != 'done' for r in self.rows(db)):
                            continue
                        row = {**row, 'instance_id': instance['id'], 'phase': 'booting', 'status': 'booting',
                               'current_step': '正在启动已分配的 H3 实例',
                               'release_status': 'pending' if row['auto_shutdown'] else None,
                               'timings': self._timings(row, 'booting')}
                        self.put(db, row)
                    self.run(pipeline, row, token, contract, client)
                    break
            except Exception:
                if row['phase'] == 'queued':
                    self.update(row, current_step='暂时无法确认算力状态，等待重查')
                else:
                    raise

    def fail(self, pipeline, row, reason):
        for task in row['task_ids']:
            pipeline.mark_video_task_failed(row['project_id'], task, reason)
        fields = {'release_status': None} if row.get('pilot') else {}
        if row.get('formal_48g'):
            fields = {'release_status': 'not_started'}
        elif row.get('admission_only'):
            fields = {'release_status': 'not_started', 'actual_cost_cny': '0'}
        self.update(row, phase='done', status='failed', current_step='批次未执行', error=reason, **fields)

    @staticmethod
    def pilot_blocker(client, contract, instance_id, instance, *, trial_48g=False):
        if instance.get('id') != instance_id or not contract.accepts(instance):
            return '无法确认指定灰度实例及镜像'
        if trial_48g:
            return client.pilot_preflight(instance, trial_48g=True)
        return client.pilot_preflight(instance)

    @staticmethod
    def formal_blocker(client, contract, instance_id, instance=None, *, datacenter_id=1):
        if instance is None:
            instance = client.get_instance(instance_id) or {}
        if instance.get('id') != instance_id or not contract.accepts(instance):
            return '无法确认指定 H3 48G 实例及镜像'
        return client.formal_48g_preflight(instance, datacenter_id=datacenter_id)

    @staticmethod
    def formal_starting(client, contract, instance_id, instance, *, datacenter_id=1):
        return (instance.get('id') == instance_id and contract.accepts(instance)
                and client.is_formal_48g_starting_instance(instance, datacenter_id=datacenter_id))

    @staticmethod
    def formal_binding_active(env, row):
        if row.get('personal_formal_48g'):
            return (personal_formal_48g_enabled(env, row['project_id'])
                    and personal_formal_48g_instance_allowed(env, row['requested_instance'])
                    and row.get('datacenter_id', 1) in personal_formal_48g_datacenters(env))
        try:
            instances = formal_48g_instances(env, row['actor'], row['project_id'])
            return bool(instances and row.get('requested_instance') in instances)
        except XiangongyunManagerError:
            return False

    def formal_dispatch_allowed(self, resolve, row):
        token, env = resolve(row)
        base = env.get('XIANGONGYUN_OPEN_API_BASE')
        if not token or digest(token) != row['credential'] or not self.formal_binding_active(env, row):
            return False
        _, contract = batch_contract(env, selected='comfyui')
        return contract_key(contract, base) == row['contract']

    @staticmethod
    def formal_running(client, contract, instance_id, instance, *, datacenter_id=1):
        return (instance.get('id') == instance_id and contract.accepts(instance)
                and client.is_formal_48g_instance(instance, datacenter_id=datacenter_id))

    def check_formal_ready(self, pipeline, row, contract, client, comfy_factory, *, admission_active=None):
        iid = row['instance_id']
        deadline = row.get('ready_deadline')
        if not isinstance(deadline, (int, float)):
            deadline = time.time() + COMFY_READY_TIMEOUT_SEC
            self.update(row, ready_deadline=deadline)
        try:
            instance = client.get_instance(iid) or {}
        except Exception:
            instance = {}
        status = str(instance.get('status') or '').lower()
        if status in {'error', 'failed', 'aborted'}:
            self.fail_unstarted(pipeline, row, client, f'H3 推理服务未就绪：仙宫云实例启动失败：{status}')
            return
        ready = False
        probe = '尚未探测'
        if status == 'running':
            if not self.formal_running(client, contract, iid, instance, datacenter_id=row.get('datacenter_id', 1)):
                self.fail_unstarted(pipeline, row, client, '48G 正式授权或实际实例规格未通过复核')
                return
            try:
                endpoint = contract.endpoint(iid)
                if row.get('protocol') == 'comfyui':
                    ready = bool(comfy_factory(endpoint, contract).ready())
                else:
                    ready, probe = client.probe_native(endpoint, contract)
                if ready:
                    probe = '自定义就绪探测'
            except Exception as exc:
                probe = type(exc).__name__
        if ready:
            try:
                allowed = not self.stop.is_set() and (admission_active is None or admission_active())
            except Exception:
                allowed = False
            if not allowed:
                self.fail_unstarted(pipeline, row, client, 'H3 48G 正式入口已停接；未提交生成')
                return
            endpoint = contract.endpoint(iid)
            self.update(row, formal_boot_observed=True, current_step='H3 实例已就绪，准备提交生成',
                        phase='comfy_next', status='running')
            self.run_comfy(pipeline, row, contract, client, endpoint, comfy_factory=comfy_factory,
                           admission_active=admission_active)
            return
        if time.time() >= deadline:
            stage = '实例启动超时' if status != 'running' else '推理服务未就绪'
            self.fail_unstarted(
                pipeline, row, client,
                f'H3 {stage}（{COMFY_READY_TIMEOUT_SEC} 秒，最后状态：{status or "未知"}，探测：{probe}）')
            return
        self.update(row, current_step='等待 H3 实例就绪与 ComfyUI 加载')

    def run(self, pipeline, row, token, contract, client, *, comfy_factory=None, admission_active=None,
            nonblocking=False):
        comfy_factory = comfy_factory or ComfyH3Client
        pid, iid = row['project_id'], row['instance_id']
        formal = bool(row.get('formal_48g'))
        try:
            instance = client.get_instance(iid) or {}
        except Exception:
            instance = {}
        if formal:
            try:
                starting = (bool(row.get('personal_formal_48g'))
                            and self.formal_starting(client, contract, iid, instance,
                                                     datacenter_id=row.get('datacenter_id', 1)))
            except Exception:
                starting = False
            if starting:
                deadline = row.get('ready_deadline')
                if not isinstance(deadline, (int, float)):
                    deadline = time.time() + COMFY_READY_TIMEOUT_SEC
                if time.time() >= deadline:
                    status = str(instance.get('status') or '').lower()
                    self.fail_unstarted(
                        pipeline, row, client,
                        f'H3 实例启动超时（{COMFY_READY_TIMEOUT_SEC} 秒，最后状态：{status or "未知"}）')
                    return
                self.update(row, phase='queued', status='queued', ready_deadline=deadline,
                            current_step='等待 H3 实例启动完成')
                return
            if (row.get('personal_formal_48g') and instance.get('id') == iid and contract.accepts(instance)
                    and str(instance.get('status') or '').lower() in {'error', 'failed', 'aborted'}):
                self.fail_unstarted(
                    pipeline, row, client,
                    f'H3 实例启动失败：{str(instance.get("status") or "").lower()}')
                return
            try:
                reason = self.formal_blocker(client, contract, iid, instance, datacenter_id=row.get('datacenter_id', 1))
                if not reason and (self.stop.is_set() or (admission_active and not admission_active())):
                    reason = 'H3 48G 正式入口已停接'
            except Exception:
                reason = '无法复核 H3 48G 实例及库存'
            if reason:
                self.fail(pipeline, row, reason)
                return
        elif row.get('pilot') or row.get('admission_only'):
            try:
                reason = self.pilot_blocker(client, contract, iid, instance, trial_48g=bool(row.get('pilot_48g')))
            except Exception:
                reason = '无法复核灰度库存或恢复报价'
            if reason:
                self.fail(pipeline, row, reason)
                return
        warm_reuse = bool(formal and contract.accepts(instance)
                          and client.is_formal_48g_instance(instance, datacenter_id=row.get('datacenter_id', 1)))
        if not contract.accepts(instance) or (instance.get('status') not in STOPPED_STATES and not warm_reuse):
            self.update(row, phase='queued', status='queued', instance_id=None, release_status=None,
                        current_step='候选实例状态变化，等待重新分配')
            return
        if warm_reuse:
            self.update(row, phase='checking', status='running', formal_boot_observed=True,
                        reuse_warm=True, current_step='复用保温中的 H3 48G 实例，正在检查推理服务')
        else:
            try:
                if formal:
                    client.boot_instance(iid, formal_48g=True)
                else:
                    client.boot_instance(iid)
            except Exception as exc:
                from ...models.xiangongyun_manager import H3BootStockRejected
                if isinstance(exc, H3BootStockRejected) and (formal or row.get('pilot') or row.get('admission_only')):
                    self.fail(pipeline, row, '原机房 GPU 库存已变化；不再尝试开机')
                elif isinstance(exc, H3BootStockRejected):
                    self.update(row, phase='queued', status='queued', instance_id=None, release_status=None,
                                current_step='等待匹配 GPU 库存')
                else:
                    self.update(row, status='failed', release_status='release_unconfirmed',
                                error='开机结果待核验；未提交生成')
                return
            self.update(row, phase='checking', current_step='等待 H3 实例就绪与 ComfyUI 加载')
        if nonblocking:
            self.update(row, ready_deadline=time.time() + COMFY_READY_TIMEOUT_SEC)
            return
        try:
            if row.get('protocol') == 'comfyui':
                endpoint = client.wait_until_ready(iid, timeout_sec=COMFY_READY_TIMEOUT_SEC, contract=contract,
                    probe_fn=lambda url: comfy_factory(url, contract).ready())
                if formal:
                    running = client.get_instance(iid) or {}
                    if running.get('id') == iid and running.get('status') == 'running':
                        self.update(row, formal_boot_observed=True)
                    if (self.stop.is_set() or (admission_active and not admission_active()) or
                            not self.formal_running(client, contract, iid, running, datacenter_id=row.get('datacenter_id', 1))):
                        raise ValueError('48G 正式授权或实际实例规格未通过复核')
            else:
                endpoint = client.wait_until_ready(iid, contract=contract)
        except Exception as exc:
            self.fail_unstarted(pipeline, row, client, f'H3 推理服务未就绪：{exc}')
            return
        if row.get('protocol') == 'comfyui':
            self.update(row, phase='comfy_next', status='running')
            self.run_comfy(pipeline, row, contract, client, endpoint, comfy_factory=comfy_factory,
                           admission_active=admission_active)
            return
        for n, task in enumerate(row['task_ids'], 1):
            if self.stop.is_set():
                for pending in row['task_ids'][n-1:]:
                    pipeline.mark_video_task_failed(pid, pending, '调度器停止，未派发')
                self.finish(row, client, 'failed', '调度器已停止；未执行的镜头不会自动重发')
                return
            self.update(row, phase='generating', status='running', current_task=task, current_step='正在生成 H3 视频')
            try:
                pipeline.process_video_task(pid, task, endpoint=endpoint, access_token=token, require_managed_endpoint=True)
                project = pipeline.read_committed_script(pid)
                result = next((t for t in project.video_tasks if t.id == task), None)
                if result is None or result.status not in {'completed', 'failed'}:
                    raise RuntimeError('no terminal outcome')
            except Exception:
                pipeline.mark_h3_task_uncertain(pid, task)
                self.update(row, phase='uncertain', status='failed', release_status='release_unconfirmed',
                            error='生成结果待核验；不会自动重发或释放实例')
                return
            if result.status == 'failed':
                for pending in row['task_ids'][n:]:
                    pipeline.mark_video_task_failed(pid, pending, '前一镜头未完成，后续未派发')
                self.finish(row, client, 'failed', 'H3 镜头未完成，请查看镜头任务')
                return
            self.update(row, completed_count=n, timings=self._extra_timings(row, 'result_validated'))
        self.finish(row, client, 'completed', None)

    def run_comfy(self, pipeline, row, contract, client, endpoint, *, comfy_factory=None, admission_active=None):
        pid = row['project_id']
        index = row['completed_count']
        if index == len(row['task_ids']):
            self.finish(row, client, 'completed', None)
            return
        tid = row['task_ids'][index]
        provider = (comfy_factory or ComfyH3Client)(endpoint, contract)
        receipt = row.get('prompt_id')
        if not receipt and self.stop.is_set():
            if row.get('formal_48g'):
                self.fail_unstarted(pipeline, row, client, '调度停止；未提交生成')
            return

        def execute(task, output):
            prompt_id = receipt
            if not prompt_id:
                images = [(ref, reference_bytes(pipeline.data_dir, ref)) for ref in task.reference_image_urls]
                if [reference_digest(data) for _, data in images] != row['references'][tid]:
                    raise ValueError('H3 参考图已变化；未提交生成')
                graph = provider.prepare(task, images)
                if row.get('formal_48g'):
                    try:
                        allowed = not self.stop.is_set() and (not admission_active or admission_active())
                    except Exception:
                        allowed = False
                    if not allowed:
                        raise ValueError('H3 48G 正式入口已停接；未提交生成')
                    if row.get('personal_formal_48g'):
                        iid = row['instance_id']
                        instance = client.get_instance(iid) or {}
                        if not self.formal_running(client, contract, iid, instance,
                                                   datacenter_id=row.get('datacenter_id', 1)):
                            raise ValueError('H3 48G 原机房或实例规格已变化；未提交生成')
                self.update(row, phase='comfy_submitting', current_task=tid, current_step='正在提交 H3 视频任务')
                prompt_id = provider.submit(graph)
                if not prompt_id:
                    raise ValueError('ComfyUI 明确拒绝工作流')
                timeout = self._inference_timeout_value(row)
                deadline = time.time() + timeout if timeout > 0 else None
                try:
                    self.update(row, phase='comfy_reading', prompt_id=prompt_id,
                                inference_deadline=deadline,
                                current_step='H3 视频生成中（GPU 推理约需数分钟，可继续等待）')
                except Exception as exc:
                    raise H3GenerationUncertain('ComfyUI 回执未能持久化') from exc
            try:
                descriptor = provider.result(prompt_id)
            except ComfyTerminalError:
                self.update(row, comfy_terminal=True)
                raise
            self.update(row, comfy_terminal=True)
            provider.download(descriptor, output)

        project = pipeline.read_committed_script(pid)
        task = next((t for t in project.video_tasks if t.id == tid), None) if project else None
        if task and task.status in {'pending', 'processing'}:
            try:
                pipeline.process_video_task(pid, tid, h3_execute=execute,
                    h3_resume=True, h3_short_edge=contract.profile['resolutions'][task.resolution],
                    h3_dimensions=contract.profile.get('dimensions', {}).get(task.resolution))
            except ComfyPending:
                return
            except Exception:
                if row['phase'] == 'comfy_reading':
                    raise  # Poll persisted receipt again, never resubmit.
                if row['phase'] != 'comfy_submitting':
                    raise
            project = pipeline.read_committed_script(pid)
            task = next((t for t in project.video_tasks if t.id == tid), None) if project else None
        if task and task.status == 'completed':
            self.update(row, phase='comfy_next', completed_count=index + 1, prompt_id=None, current_task=None,
                        comfy_terminal=False, inference_deadline=None,
                        timings=self._extra_timings(row, 'result_validated', phase='comfy_next'))
            if index + 1 == len(row['task_ids']):
                self.finish(row, client, 'completed', None)
        elif task and task.status == 'failed' and (row['phase'] != 'comfy_reading' or row.get('comfy_terminal')):
            for pending in row['task_ids'][index+1:]:
                pipeline.mark_video_task_failed(pid, pending, '前一镜头未完成，后续未派发')
            self.finish(row, client, 'failed', 'H3 镜头未完成，请查看镜头任务')
        else:
            pipeline.mark_h3_task_uncertain(pid, tid)
            self.update(row, phase='uncertain', status='failed', release_status='release_unconfirmed',
                        error='ComfyUI 执行结果待核验；不会自动重发或释放实例')

    @staticmethod
    def _inference_timeout_value(row):
        value = row.get('inference_timeout_sec')
        if type(value) is int:
            return max(0, min(value, MAX_INFERENCE_TIMEOUT_SEC))
        return DEFAULT_INFERENCE_TIMEOUT_SEC

    def ensure_inference_deadline(self, row):
        timeout = self._inference_timeout_value(row)
        if timeout <= 0:
            return None
        deadline = row.get('inference_deadline')
        if isinstance(deadline, (int, float)) and not isinstance(deadline, bool):
            return float(deadline)
        timings = row.get('timings') if isinstance(row.get('timings'), dict) else {}
        started = timings.get('comfy_reading')
        if not isinstance(started, (int, float)) or isinstance(started, bool):
            started = timings.get('comfy_submitting')
        if not isinstance(started, (int, float)) or isinstance(started, bool):
            started = time.time()
        deadline = float(started) + timeout
        self.update(row, inference_timeout_sec=timeout, inference_deadline=deadline)
        return deadline

    def inference_timed_out(self, row):
        deadline = self.ensure_inference_deadline(row)
        return deadline is not None and time.time() >= deadline

    def inference_timeout_reason(self, row):
        timeout = self._inference_timeout_value(row)
        minutes = max(1, (timeout + 59) // 60)
        return f'H3 推理超时（{timeout} 秒，约 {minutes} 分钟）；已停止等待并尝试释放实例，不自动重发'

    def fail_inference_timeout(self, pipeline, row, client):
        pid = row['project_id']
        index = row.get('completed_count', 0)
        reason = self.inference_timeout_reason(row)
        for offset, task in enumerate(row['task_ids'][index:]):
            pipeline.mark_video_task_failed(
                pid, task, reason if offset == 0 else '前一镜头推理超时，后续未派发')
        self.finish(row, client, 'failed', reason)

    def fail_unstarted(self, pipeline, row, client, reason):
        for task in row['task_ids']:
            pipeline.mark_video_task_failed(row['project_id'], task, reason)
        self.finish(row, client, 'failed', reason)

    def finish(self, row, client, status, error):
        completed_key = ('result_validated',) if status == 'completed' else ()
        if not row['auto_shutdown']:
            self.update(row, phase='done', status=status, error=error, current_step='批次结束',
                        timings=self._extra_timings(row, *completed_key, phase='done'))
            return
        if row.get('formal_48g'):
            idle = row.get('warm_idle_sec')
            if status == 'completed' and type(idle) is int and idle > 0 and row.get('instance_id'):
                minutes = max(1, (idle + 59) // 60)
                until = time.time() + idle
                self.update(row, phase='done', status=status, error=error, release_status='warm',
                            warm_until=until, formal_boot_observed=True,
                            current_step=f'已完成，实例保温复用中（最多 {minutes} 分钟），超时自动释放',
                            timings=self._extra_timings(row, *completed_key, phase='done'))
                return
            self.update(row, phase='observing_release', status=status, error=error,
                        current_step='等待仙宫云确认释放', release_status='release_pending', warm_until=None,
                        timings=self._extra_timings(row, *completed_key, 'release_started', phase='observing_release'))
            self.observe_release(row, client)
            return
        timings = self._extra_timings(row, *completed_key, 'release_started', phase='releasing')
        self.update(row, phase='releasing', status=status, error=error, current_step='批次结束',
                    release_status='releasing', timings=timings)
        try:
            result = client.release_and_verify(row['instance_id'])
        except Exception:
            result = 'release_unconfirmed'
        if row.get('admission_only') and result == 'released':
            self.update(row, phase='observing_release', release_status='release_requested',
                        timings=self._extra_timings(row, 'release_started', phase='observing_release'))
            self.observe_release(row, client)
        elif result == 'released':
            self.update(row, phase='done', release_status=result,
                        timings=self._extra_timings(row, 'released', phase='done'))
        else:
            self.update(row, phase='observing_release', release_status=result)

    def observe_release(self, row, client):
        try:
            instance = client.get_instance(row['instance_id']) or {}
        except Exception:
            instance = {}
        formal = bool(row.get('formal_48g'))
        if formal and instance.get('id') != row['instance_id']:
            return
        status = str(instance.get('status', '')).lower()
        if formal and status == 'shutdown' and not row.get('formal_boot_observed'):
            # An acknowledged boot can still be in flight while the provider reports the old shutdown state.
            return
        if formal and not row.get('formal_boot_observed') and status in RELEASEABLE_STATES | {'shutdown_backing_up'}:
            self.update(row, formal_boot_observed=True)
        if status == 'shutdown' and (not row.get('admission_only') or instance.get('id') == row['instance_id']):
            self.update(row, phase='done', release_status='released', warm_until=None,
                        timings=self._extra_timings(row, 'released', phase='done'))
        elif row['phase'] == 'releasing':
            self.update(row, phase='observing_release', release_status='release_unconfirmed')
        elif row.get('release_status') == 'release_pending' and status in RELEASEABLE_STATES:
            # The first window expired while the instance was still booting, so no release was
            # ever sent. Send exactly one now; an unknown outcome is never replayed.
            if formal or row.get('admission_only'):
                self.update(row, release_status='release_unconfirmed')
            try:
                if formal:
                    response = client.shutdown_release_gpu(row['instance_id'], formal_48g=True)
                else:
                    response = client.shutdown_release_gpu(row['instance_id'])
            except Exception:
                self.update(row, release_status='release_unconfirmed')
                return
            if not isinstance(response, dict) or response.get('success') is not True:
                self.update(row, release_status='release_failed')
            else:
                self.update(row, release_status='release_requested')

    def tick_warm(self, row, resolve):
        """Release a formal warm instance once its idle lease expires or is superseded."""
        instance_id = row.get('instance_id')
        if not instance_id:
            self.update(row, phase='done', release_status='released', warm_until=None)
            return
        with self.db() as db:
            rows = self.rows(db)
        for other in rows:
            if other['batch_id'] == row['batch_id']:
                continue
            other_instance = other.get('instance_id') or other.get('requested_instance')
            if (other_instance != instance_id or other.get('actor') != row.get('actor')
                    or other.get('credential') != row.get('credential')):
                continue
            if other['phase'] != 'done':
                return
            if (other.get('release_status') == 'warm'
                    and (other.get('warm_until') or 0) >= (row.get('warm_until') or 0)):
                # A newer warm lease owns the instance; this receipt is superseded.
                self.update(row, release_status='warm_reused', warm_until=None)
                return
        until = row.get('warm_until')
        if until is not None and time.time() < float(until):
            return
        try:
            token, env = resolve(row)
            base = env.get('XIANGONGYUN_OPEN_API_BASE')
            authorized = bool(token and digest(token) == row['credential']
                              and base == row.get('management_base'))
        except Exception:
            authorized = False
        if not authorized:
            self.update(row, current_step='实例保温到期，等待原账号管理凭证释放')
            return
        client = XiangongyunClient(token, **({'open_api_base': base} if base else {}))
        self.update(row, phase='observing_release', release_status='release_pending', warm_until=None,
                    current_step='实例保温到期，正在释放 GPU',
                    timings=self._extra_timings(row, 'release_started', phase='observing_release'))
        self.observe_release(row, client)
