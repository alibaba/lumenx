import os
import time
from types import MappingProxyType
from typing import Callable, Dict, Any, List, Optional
from .models import AssetUnit, StoryboardFrame, Character, Scene, Prop, GenerationStatus, ImageAsset, ImageVariant
from ...models.image import WanxImageModel
from ...utils import get_logger
from ...utils.oss_utils import is_object_key
from ...utils.json_storage import StorageError

logger = get_logger(__name__)


def _selected_image_url(channel: AssetUnit | ImageAsset | None) -> str | None:
    if channel is None:
        return None
    if isinstance(channel, ImageAsset):
        selected_id, variants = channel.selected_id, channel.variants
    else:
        selected_id, variants = channel.selected_image_id, channel.image_variants
    if selected_id:
        return next((variant.url for variant in variants if variant.id == selected_id and variant.url), None)
    return None


def storyboard_reference_url(asset: Character | Scene | Prop, shot_size: str | None = None) -> str | None:
    """Return the saved/selected reference, never an unselected candidate."""
    if not isinstance(asset, Character):
        return _selected_image_url(asset.image_asset) or asset.image_url

    head = (asset.head_shot, asset.headshot_asset)
    body = (asset.full_body, asset.full_body_asset)
    sheet = (asset.reference_sheet, asset.three_views, asset.three_view_asset)
    if shot_size in {"大特写", "特写", "近景"}:
        channels, fallback = (*head, *sheet, *body), (
            asset.headshot_image_url, asset.avatar_url, asset.three_view_image_url, asset.full_body_image_url,
        )
    elif shot_size in {"全景", "远景", "大远景"}:
        channels, fallback = (*body, *sheet, *head), (
            asset.full_body_image_url, asset.three_view_image_url, asset.headshot_image_url, asset.avatar_url,
        )
    else:
        channels, fallback = (*sheet, *body, *head), (
            asset.three_view_image_url, asset.full_body_image_url, asset.headshot_image_url, asset.avatar_url,
        )
    return next((url for channel in channels if (url := _selected_image_url(channel))), None) or next(
        (url for url in (*fallback, asset.image_url) if url), None,
    )


def _direct_storyboard_reference_urls(frame, characters, scene):
    by_character = {asset.id: asset for asset in characters}
    assets = [by_character[key] for key in frame.character_ids if key in by_character]
    if scene is not None:
        assets.append(scene)
    return [url for asset in assets if (url := storyboard_reference_url(asset, frame.shot_size))]


def prepare_storyboard_prompt(frame: StoryboardFrame, characters: List[Character], scene: Optional[Scene], prompt: Optional[str]) -> str:
    """One prompt policy for legacy rendering and frozen Core frame requests."""
    descriptions = []
    for char_id in frame.character_ids:
        char = next((c for c in characters if c.id == char_id), None)
        if char:
            descriptions.append(f"{char.name} ({char.description})")
    char_text = ", ".join(descriptions)
    if not prompt:
        prompt = f"Storyboard Frame: {frame.action_description}. "
        if char_text:
            prompt += f"Characters: {char_text}. "
        if scene:
            prompt += f"Location: {scene.name}, {scene.description}. "
        prompt += f"Camera: {frame.camera_angle}"
        if frame.camera_movement:
            prompt += f", {frame.camera_movement}"
        prompt += "."
    elif char_text and char_text not in prompt:
        prompt = f"{prompt} Characters: {char_text}."
    return prompt


def _default_output_root(output_dir: str, leaf: str) -> str:
    normalized = os.path.normpath(os.fspath(output_dir))
    if os.path.basename(normalized) == leaf:
        parent = os.path.dirname(normalized)
        if parent:
            return parent
    return "output"


def _resolve_output_ref(output_root: str, value: str) -> Optional[str]:
    raw = (value or "").strip()
    if not raw:
        return None
    for prefix in ("/files/outputs/", "/files/output/", "/files/", "files/", "output/", "outputs/"):
        if raw.startswith(prefix):
            raw = raw[len(prefix):]
            break
    root = os.path.realpath(output_root)
    if os.path.isabs(raw):
        candidate = os.path.realpath(raw)
    else:
        candidate = os.path.realpath(os.path.join(root, raw.lstrip("/")))
    if candidate == root or candidate.startswith(root + os.sep):
        return candidate
    return None

class StoryboardGenerator:
    def __init__(
        self, config: Dict[str, Any] = None,
        *, before_generation: Optional[Callable[[], None]] = None, env=None,
    ):
        self.config = config or {}
        self._env = None if env is None else MappingProxyType(dict(env))
        self._before_generation = before_generation
        self.output_dir = self.config.get('output_dir', 'output/storyboard')
        self.output_root = self.config.get('output_root') or _default_output_root(self.output_dir, "storyboard")
        model_config = dict(self.config.get('model') or {})
        model_config.setdefault('output_root', self.output_root)
        self.model_config = model_config
        self.model = WanxImageModel(model_config, **({"env": self._env} if self._env is not None else {}))
        self._mulerouter_image_model = None
        self._minimax_image_model = None

    def _get_model_for(self, model_name: Optional[str]) -> "WanxImageModel":
        if model_name and model_name.startswith("gpt-image"):
            if self._mulerouter_image_model is None:
                from ...models.mulerouter import MuleRouterImageModel
                self._mulerouter_image_model = MuleRouterImageModel(self.model_config, **({"env": self._env} if self._env is not None else {}))
            return self._mulerouter_image_model
        if model_name and (model_name.startswith("minimax") or model_name.startswith("image-01")):
            if self._minimax_image_model is None:
                from ...models.minimax_image import MinimaxImageModel
                self._minimax_image_model = MinimaxImageModel(self.model_config, **({"env": self._env} if self._env is not None else {}))
            return self._minimax_image_model
        return self.model

    def _check_storage(self, check_current: Optional[Callable[[], None]] = None) -> None:
        if self._before_generation is not None:
            self._before_generation()
        if check_current is not None:
            check_current()

    def _rel_output_path(self, path: str) -> str:
        return os.path.relpath(path, self.output_root)

    def _resolve_output_ref(self, value: str) -> Optional[str]:
        return _resolve_output_ref(self.output_root, value)

    def generate_storyboard(self, script: Any, characters: List[Character] = None, scenes: List[Scene] = None) -> Any:
        """Generates images for all frames in the storyboard.

        ``characters`` / ``scenes`` accept the resolver-merged lists
        (Episode → Series → Global). When omitted they fall back to the
        script's own local lists, preserving prior behavior."""
        logger.info(f"Generating storyboard for script: {script.title}")
        resolved_characters = characters if characters is not None else script.characters
        resolved_scenes = scenes if scenes is not None else script.scenes
        
        total_frames = len(script.frames)
        for i, frame in enumerate(script.frames):
            logger.info(f"Generating frame {i+1}/{total_frames}: {frame.id}")
            
            # Skip if already completed (unless force regeneration is needed, but for now we skip)
            if frame.status == GenerationStatus.COMPLETED and frame.image_url:
                continue
                
            # Find scene for this frame
            scene = next((s for s in resolved_scenes if s.id == frame.scene_id), None)
            
            self.generate_frame(frame, resolved_characters, scene)
            
        return script

    def generate_frame(self, frame: StoryboardFrame, characters: List[Character], scene: Scene, ref_image_path: str = None, ref_image_paths: List[str] = None, prompt: str = None, batch_size: int = 1, size: str = None, model_name: str = None, *, check_current: Optional[Callable[[], None]] = None) -> StoryboardFrame:
        """Generates a storyboard frame image."""
        self._check_storage(check_current)
        original_selection = frame.rendered_image_asset.selected_id if frame.rendered_image_asset else None
        original_image_url = frame.image_url
        original_rendered_url = frame.rendered_image_url
        frame.status = GenerationStatus.PROCESSING
        
        # Default size for storyboard (landscape)
        effective_size = size or "1024*576"
        
        asset_ref_paths = list(ref_image_paths or ())
        if ref_image_path:
            asset_ref_paths.append(ref_image_path)
        if not asset_ref_paths:
            # Direct renderer callers can still omit the pre-resolved paths.
            for url in _direct_storyboard_reference_urls(frame, characters, scene):
                if is_object_key(url, env=self._env) or url.startswith(("http://", "https://")):
                    asset_ref_paths.append(url)
                else:
                    path = self._resolve_output_ref(url)
                    if path and os.path.isfile(path):
                        asset_ref_paths.append(path)
        asset_ref_paths = list(dict.fromkeys(asset_ref_paths))
        prompt = prepare_storyboard_prompt(frame, characters, scene, prompt)
        
        # Store the optimized prompt
        frame.image_prompt = prompt
        
        # Initialize rendered_image_asset if not present
        if not frame.rendered_image_asset:
            frame.rendered_image_asset = ImageAsset(asset_id=frame.id, asset_type="storyboard_frame")

        try:
            import uuid
            
            for _ in range(batch_size):
                variant_id = str(uuid.uuid4())
                output_filename = f"{frame.id}_{variant_id}.png"
                output_path = os.path.join(self.output_dir, output_filename)
                
                # Ensure output directory exists
                os.makedirs(os.path.dirname(output_path), exist_ok=True)

                
                # Use I2I if reference images are available
                # Pass collected asset paths to model
                logger.info(f"[Storyboard] Calling model.generate with {len(asset_ref_paths)} reference images using model {model_name or 'default'}")
                self._check_storage(check_current)
                model = self._get_model_for(model_name)
                model.generate(
                    prompt, output_path, ref_image_paths=asset_ref_paths, size=effective_size, model_name=model_name,
                    **({"strict_references": True} if model_name and model is self.model else {}),
                )
                self._check_storage(check_current)
                
                # Store relative path for frontend serving
                rel_path = self._rel_output_path(output_path)
                
                # Create Variant
                variant = ImageVariant(
                    id=variant_id,
                    url=rel_path,
                    prompt_used=prompt,
                    created_at=time.time()
                )
                frame.rendered_image_asset.variants.append(variant)
                
                # Auto-select the latest one
                frame.rendered_image_asset.selected_id = variant_id
            
            # Sync legacy fields
            selected_variant = next((v for v in frame.rendered_image_asset.variants if v.id == frame.rendered_image_asset.selected_id), None)
            if selected_variant:
                frame.rendered_image_url = selected_variant.url
                frame.image_url = selected_variant.url
                
            frame.updated_at = time.time()
            frame.status = GenerationStatus.COMPLETED
            
            # Try uploading to OSS if configured - store Object Key (not full URL)
            try:
                from ...utils.oss_utils import OSSImageUploader
                uploader = OSSImageUploader(**({"env": self._env, "output_root": self.output_root} if self._env is not None else {}))
                if uploader.is_configured:
                    # Upload the selected variant
                    if selected_variant:
                        # Construct local path from relative path
                        local_path = self._resolve_output_ref(selected_variant.url)
                        if local_path and os.path.exists(local_path):
                            # Upload and get Object Key (not full URL)
                            self._check_storage(check_current)
                            object_key = uploader.upload_file(
                                local_path, 
                                sub_path=f"storyboard"
                            )
                            self._check_storage(check_current)
                            if object_key:
                                logger.info(f"Uploaded frame {frame.id} to OSS: {object_key}")
                                # Store Object Key (will be converted to signed URL on API response)
                                selected_variant.url = object_key
                                frame.rendered_image_url = object_key
                                frame.image_url = object_key
            except StorageError:
                raise
            except Exception as e:
                self._check_storage(check_current)
                logger.error(f"Failed to upload frame {frame.id} to OSS: {e}")
                # Continue even if OSS upload fails
                
        except StorageError:
            raise
        except Exception as e:
            self._check_storage(check_current)
            logger.error(f"Failed to generate frame {frame.id}: {e}")
            # Partial candidates remain available, but a failed batch must not
            # silently change the user's selection or leave legacy URLs stale.
            frame.rendered_image_asset.selected_id = original_selection
            frame.image_url = original_image_url
            frame.rendered_image_url = original_rendered_url
            frame.status = GenerationStatus.FAILED
            
        return frame
