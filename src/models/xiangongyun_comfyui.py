"""Opt-in ComfyUI H3 batch protocol; workflow data is operator-owned."""
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
from dataclasses import dataclass

import requests

from .xiangongyun import H3GenerationUncertain
from .xiangongyun_manager import H3NativeContract, XiangongyunManagerError

PREFIX = 'XIANGONGYUN_H3_COMFYUI_'
IMAGE_LIMIT = 20 * 1024 * 1024
VIDEO_LIMIT = 256 * 1024 * 1024


class ComfyTerminalError(ValueError):
    """The matching history entry is terminal but cannot yield a movie."""


class ComfyPending(Exception):
    """Known submission; only read it again."""


def _input_keys(inputs, node):
    required = inputs.get('required', {})
    optional = inputs.get('optional', {})
    allowed = required.keys() | optional.keys()
    # VHS advertises format-specific widget names under the format selector.
    fmt = required.get('format')
    if isinstance(fmt, list) and len(fmt) > 1 and isinstance(fmt[1], dict):
        widgets = fmt[1].get('formats', {}).get(node.get('format'), [])
        allowed |= {widget[0] for widget in widgets if isinstance(widget, list) and widget}
    dynamic = {**required, **optional}
    present = node.keys() | {key.partition('.')[0] for key in node if _autogrow_key(dynamic, key)}
    return required.keys() <= present and all(
        key in allowed or _autogrow_key(dynamic, key) for key in node
    )


def _autogrow_key(optional, key):
    group, _, child = key.partition('.')
    spec = optional.get(group)
    if not (child and isinstance(spec, list) and len(spec) > 1 and spec[0] == 'COMFY_AUTOGROW_V3'):
        return False
    template = spec[1]['template']
    if 'names' in template:
        return child in template['names']
    prefix = template['prefix']
    index = child.removeprefix(prefix)
    return child.startswith(prefix) and bool(re.fullmatch(r'0|[1-9][0-9]?', index)) and int(index) < template['max']


def _without_unused_references(graph, references, count):
    unused = {node for node, _ in references[count:]}
    return {
        nid: {**node, 'inputs': {
            key: value for key, value in node['inputs'].items()
            if not (isinstance(value, list) and len(value) == 2 and isinstance(value[0], str)
                    and type(value[1]) is int and value[0] in unused)
        }} for nid, node in graph.items() if nid not in unused
    }


@dataclass(frozen=True)
class H3ComfyContract(H3NativeContract):
    profile: dict | None = None

    def accepts_reference_count(self, count):
        maximum = len(self.profile['slots']['references'])
        return self.profile.get('min_references', maximum) <= count <= maximum

    @classmethod
    def from_env(cls, env):
        try:
            path = Path(env[PREFIX + 'PROFILE'])
            with path.open('rb') as f:
                raw = f.read(2 * 1024 * 1024 + 1)
            if len(raw) > 2 * 1024 * 1024:
                raise ValueError
            profile = json.loads(raw)
            image, port = profile['image_id'], profile['port']
            if not isinstance(image, str) or not image or type(port) is not int or not 1 <= port <= 65535:
                raise ValueError
            graph, slots = profile['workflow'], profile['slots']
            if not graph or any(not isinstance(n['class_type'], str) or not isinstance(n['inputs'], dict) for n in graph.values()):
                raise ValueError
            refs = slots['references']
            if not 1 <= len(refs) <= 9 or profile['output_node'] not in graph:
                raise ValueError
            specs = profile['resolutions']
            if not specs or any(not re.fullmatch(r'[0-9]{3,4}p', k) or type(v) is not int or v != int(k[:-1]) for k, v in specs.items()):
                raise ValueError
            if 'short_edge' in slots:
                size_slots = [slots['short_edge']]
            elif 'width' in slots and 'height' in slots:
                size_slots = [slots['width'], slots['height']]
                dims = profile.get('dimensions')
                if not isinstance(dims, dict) or set(dims) != set(specs):
                    raise ValueError
                for res, pair in dims.items():
                    if (not isinstance(pair, list) or len(pair) != 2
                            or any(type(x) is not int or x <= 0 for x in pair) or min(pair) != specs[res]):
                        raise ValueError
            else:
                raise ValueError
            bindings = [tuple(v) for v in [slots['prompt'], slots['seconds'], *size_slots, *refs]]
            if len(set(bindings)) != len(bindings) or any(k not in graph[n]['inputs'] for n, k in bindings):
                raise ValueError
            minimum = profile.get('min_references', len(refs))
            if type(minimum) is not int or not 1 <= minimum <= len(refs):
                raise ValueError
            if minimum < len(refs):
                ref_nodes = {n for n, _ in refs}
                if (len(ref_nodes) != len(refs) or profile['output_node'] in ref_nodes
                        or any(n in ref_nodes for n, _ in bindings[:len(bindings) - len(refs)])):
                    raise ValueError
            if not profile['durations'] or any(type(v) is not int or not 3 <= v <= 15 for v in profile['durations']):
                raise ValueError
            if not re.fullmatch(r'[a-zA-Z0-9_-]+', profile['output_key']):
                raise ValueError
        except (KeyError, TypeError, AttributeError, ValueError, OSError) as exc:
            raise XiangongyunManagerError('缺少有效的 H3 ComfyUI 服务端工作流配置') from exc
        return cls(image, port, '/object_info', frozenset(), env.get(PREFIX + 'TOKEN', ''), profile)


def pilot_scope(env, actor, project):
    return bool(actor and actor == env.get(PREFIX + 'PILOT_ACTOR')
                and project and project == env.get(PREFIX + 'PILOT_PROJECT'))


def pilot_instance(env, actor, project):
    if env.get(PREFIX + 'PILOT_ENABLED') != '1' or not pilot_scope(env, actor, project):
        return None
    instance = env.get(PREFIX + 'PILOT_INSTANCE', '')
    if not _part(instance) or not re.fullmatch(r'[a-z0-9][a-z0-9-]{0,49}', instance):
        raise XiangongyunManagerError('灰度实例未配置')
    return instance


MAX_FORMAL_48G_CONCURRENCY = 5


def _valid_instance_id(value):
    return isinstance(value, str) and bool(re.fullmatch(r'[a-z0-9][a-z0-9-]{0,49}', value))


def _formal_48g_pool(env):
    prefix = PREFIX + 'FORMAL_48G_'
    raw = env.get(prefix + 'INSTANCES')
    if raw is not None and str(raw).strip() != '':
        if not isinstance(raw, str):
            raise XiangongyunManagerError('H3 48G 正式实例池配置无效')
        instances = tuple(part.strip() for part in raw.split(','))
        if (any(not _valid_instance_id(instance) for instance in instances)
                or len(set(instances)) != len(instances)
                or len(instances) > MAX_FORMAL_48G_CONCURRENCY):
            raise XiangongyunManagerError('H3 48G 正式实例池配置无效')
        return instances
    instance = env.get(prefix + 'INSTANCE', '')
    if not _valid_instance_id(instance):
        raise XiangongyunManagerError('H3 48G 正式入口未绑定有效实例')
    return (instance,)


def formal_48g_projects(env):
    prefix = PREFIX + 'FORMAL_48G_'
    raw = env.get(prefix + 'PROJECTS')
    if raw is not None and str(raw).strip() != '':
        if not isinstance(raw, str):
            return frozenset()
        return frozenset(project.strip() for project in raw.split(',') if project.strip())
    project = env.get(prefix + 'PROJECT')
    return frozenset({project}) if project else frozenset()


def formal_48g_scope(env, project):
    return bool(project and project in formal_48g_projects(env))


def formal_48g_instances(env, actor, project):
    prefix = PREFIX + 'FORMAL_48G_'
    if not formal_48g_scope(env, project):
        return None
    if not actor or actor != env.get(prefix + 'ACTOR') or env.get(prefix + 'ENABLED') != '1':
        raise XiangongyunManagerError('H3 48G 正式入口已停接或当前账号未获授权')
    instances = _formal_48g_pool(env)
    if pilot_instance(env, actor, project):
        raise XiangongyunManagerError('H3 48G 正式入口与灰度绑定冲突')
    return instances


def formal_48g_instance(env, actor, project):
    instances = formal_48g_instances(env, actor, project)
    return instances[0] if instances else None


def formal_48g_concurrency_limit(env, *, instances=None, personal=False):
    prefix = PREFIX + 'FORMAL_48G_'
    raw = env.get(prefix + 'MAX_CONCURRENCY')
    if raw is not None and str(raw).strip() != '':
        try:
            limit = int(str(raw).strip())
        except (TypeError, ValueError) as exc:
            raise XiangongyunManagerError('H3 48G 并发数配置无效') from exc
        if not 1 <= limit <= MAX_FORMAL_48G_CONCURRENCY:
            raise XiangongyunManagerError('H3 48G 并发数配置无效')
    else:
        limit = min(len(instances), MAX_FORMAL_48G_CONCURRENCY) if instances else 1
    if instances:
        limit = min(limit, len(instances))
    return max(1, limit)


def personal_formal_48g_scope(env, project):
    return bool(project and project not in formal_48g_projects(env) | {env.get(PREFIX + 'PILOT_PROJECT')})


def personal_formal_48g_enabled(env, project):
    return (env.get(PREFIX + 'FORMAL_48G_PERSONAL_ENABLED') == '1'
            and personal_formal_48g_scope(env, project))


def personal_formal_48g_datacenters(env):
    value = env.get(PREFIX + 'FORMAL_48G_PERSONAL_DATACENTER_IDS', '1')
    if not isinstance(value, str) or not re.fullmatch(r'[1-9][0-9]*(?:\s*,\s*[1-9][0-9]*)*', value.strip()):
        return frozenset()
    return frozenset(int(part) for part in value.split(','))


def personal_formal_48g_instance_allowed(env, instance_id):
    prefix = PREFIX + 'FORMAL_48G_'
    reserved = {env.get(PREFIX + 'PILOT_INSTANCE')}
    for key in ('INSTANCE', 'INSTANCES'):
        raw = env.get(prefix + key)
        if isinstance(raw, str):
            reserved.update(part.strip() for part in raw.split(',') if part.strip())
    return bool(_valid_instance_id(instance_id) and instance_id not in reserved)


def batch_contract(env, protocol=None, *, selected=None):
    selected = selected or env.get('XIANGONGYUN_H3_BATCH_PROTOCOL', 'legacy')
    if selected not in {'legacy', 'comfyui'} or (protocol is not None and selected != protocol):
        raise XiangongyunManagerError('H3 执行协议未配置或已更改')
    return selected, (H3ComfyContract if selected == 'comfyui' else H3NativeContract).from_env(env)


def reference_bytes(root, path):
    root = Path(root).resolve()
    file = (root / path).resolve()
    if not file.is_relative_to(root) or file.suffix.lower() not in {'.png', '.jpg', '.jpeg', '.webp'} or not file.is_file():
        raise ValueError('参考图不是可用的项目图片')
    with file.open('rb') as f:
        data = f.read(IMAGE_LIMIT + 1)
    if not 0 < len(data) <= IMAGE_LIMIT:
        raise ValueError('参考图大小超出限制')
    return data


def reference_digest(data):
    return hashlib.sha256(data).hexdigest()


def _part(value):
    return isinstance(value, str) and bool(re.fullmatch(r'[A-Za-z0-9_-][A-Za-z0-9._-]{0,199}', value))


class ComfyH3Client:
    def __init__(self, endpoint, contract):
        self.endpoint = endpoint
        self.profile = contract.profile
        self.headers = {'Authorization': f'Bearer {contract.inference_token}'} if contract.inference_token else {}

    def request(self, method, path, **kwargs):
        return requests.request(method, self.endpoint + path, headers=self.headers,
                                timeout=(5, 25), allow_redirects=False, **kwargs)

    def json(self, method, path, **kwargs):
        with self.request(method, path, **kwargs) as response:
            if response.status_code != 200:
                raise ValueError('ComfyUI 请求未成功')
            return response.json()

    def ready(self):
        try:
            schema = self.json('GET', '/object_info')
            graph = self.profile['workflow']
            refs = self.profile['slots']['references']
            minimum = self.profile.get('min_references', len(refs))
            for candidate in (graph, _without_unused_references(graph, refs, minimum)):
                for node in candidate.values():
                    if not _input_keys(schema[node['class_type']]['input'], node['inputs']):
                        return False
            return True
        except (KeyError, TypeError, AttributeError, ValueError, requests.RequestException):
            return False

    def prepare(self, task, images):
        graph = json.loads(json.dumps(self.profile['workflow']))
        slots = self.profile['slots']
        def assign(slot, value):
            node, key = slot
            graph[node]['inputs'][key] = value
        assign(slots['prompt'], task.prompt)
        assign(slots['seconds'], task.duration)
        if 'short_edge' in slots:
            assign(slots['short_edge'], self.profile['resolutions'][task.resolution])
        else:
            width, height = self.profile['dimensions'][task.resolution]
            assign(slots['width'], width)
            assign(slots['height'], height)
        if not self.profile.get('min_references', len(slots['references'])) <= len(images) <= len(slots['references']):
            raise ValueError('ComfyUI 参考图数量不兼容')
        graph = _without_unused_references(graph, slots['references'], len(images))
        for index, ((path, data), slot) in enumerate(zip(images, slots['references']), 1):
            name = f'{task.id}_{index}{Path(path).suffix.lower()}'
            result = self.json('POST', '/upload/image', files={'image': (name, data)}, data={'overwrite': 'false'})
            name, sub = result.get('name'), result.get('subfolder', '')
            if not _part(name) or sub or result.get('type') != 'input':
                raise ValueError('ComfyUI 参考图上传回执无效')
            assign(slot, name)
        return graph

    def submit(self, graph):
        try:
            with self.request('POST', '/prompt', json={'prompt': graph}) as response:
                receipt = response.json()
                if response.status_code == 400 and isinstance(receipt, dict) and receipt.get('error') and not receipt.get('prompt_id'):
                    return None
                pid = receipt.get('prompt_id')
                if response.status_code == 200 and _part(pid):
                    return pid
        except (requests.RequestException, ValueError, AttributeError):
            pass
        raise H3GenerationUncertain('ComfyUI 提交结果待核验')

    def result(self, pid):
        try:
            entry = self.json('GET', '/history/' + pid)[pid]
            status = entry['status']
            outcome = status.get('status_str')
        except (KeyError, TypeError, AttributeError, ValueError, requests.RequestException) as exc:
            raise ComfyPending from exc
        if outcome == 'error':
            raise ComfyTerminalError('ComfyUI 任务执行失败')
        if outcome != 'success' or status.get('completed') is not True:
            raise ComfyPending
        outputs = entry.get('outputs')
        node = outputs.get(self.profile['output_node']) if isinstance(outputs, dict) else None
        files = node.get(self.profile['output_key']) if isinstance(node, dict) else None
        if not isinstance(files, list) or len(files) != 1 or not isinstance(files[0], dict):
            raise ComfyTerminalError('ComfyUI 未提供唯一的原片输出')
        f = files[0]
        name, sub = f.get('filename'), f.get('subfolder', '')
        if (not _part(name) or not name.lower().endswith('.mp4') or f.get('type') != 'output'
                or not isinstance(sub, str) or (sub and any(not _part(p) for p in sub.split('/')))):
            raise ComfyTerminalError('ComfyUI 原片文件描述无效')
        return {'filename': name, 'subfolder': sub, 'type': 'output'}

    def download(self, params, target):
        tmp = None
        try:
            with self.request('GET', '/view', params=params, stream=True) as response:
                if response.status_code != 200:
                    raise ComfyPending
                with tempfile.NamedTemporaryFile(dir=Path(target).parent, delete=False) as f:
                    tmp = f.name
                    total = 0
                    for chunk in response.iter_content(65536):
                        total += len(chunk)
                        if total > VIDEO_LIMIT:
                            raise ValueError('ComfyUI 原片过大')
                        f.write(chunk)
                    if not total:
                        raise ComfyPending
                os.replace(tmp, target)
        except (requests.RequestException, OSError) as exc:
            raise ComfyPending from exc
        finally:
            if tmp is not None:
                Path(tmp).unlink(missing_ok=True)
