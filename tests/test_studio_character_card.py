import pytest


def test_character_rename_preserves_active_references_and_replacement_history(tmp_path, monkeypatch):
    from unittest.mock import Mock
    from src.apps.comic_gen import pipeline as module
    from src.apps.comic_gen.models import Character, Script, StoryboardFrame

    for name in ("AssetGenerator", "StoryboardGenerator", "AudioGenerator", "ExportManager"):
        monkeypatch.setattr(module, name, Mock())
    pipe = module.ComicGenPipeline(data_dir=tmp_path / "data", script_processor=Mock(), warmup_demucs=False)
    try:
        pipe.scripts["p"] = Script(id="p", title="Project", original_text="Alice enters", created_at=1, updated_at=1,
            characters=[Character(id="c", name="Alice", description="role"), Character(id="d", name="Other", description="role")],
            frames=[StoryboardFrame(id="f", scene_id="s", character_ids=["c"], speaker="Alice",
                                    visual_description="[character1:Alice] and [character2:Other]")])
        pipe._commit_storage("projects.json")
        before = pipe.read_committed_script("p")
        with pytest.raises(ValueError, match="重复"):
            pipe.rename_character("p", "c", "Other", expected_revision=before.revision)
        saved = pipe.rename_character("p", "c", "Alicia", expected_revision=before.revision)
        assert saved.characters[0].id == "c"
        assert saved.frames[0].speaker == "Alicia"
        assert saved.frames[0].visual_description == "[character1:Alicia] and [character2:Other]"
        assert saved.original_text == "Alice enters"
        with pytest.raises(ValueError, match="仍被分镜引用"):
            pipe.delete_character("p", "c")
        pipe.add_uploaded_asset_variant("p", "character", "c", "reference_sheet", "uploads/first.png")
        saved = pipe.add_uploaded_asset_variant("p", "character", "c", "reference_sheet", "uploads/second.png")
        character = saved.characters[0]
        assert character.image_url == "uploads/second.png"
        assert len(character.reference_sheet.image_variants) == 2
    finally:
        pipe.close()

