"""Regenerate the kit's portable capability index from local definitions."""
from pathlib import Path
import sys

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root/"src"))
from mathagent_kit import registry, installer


def update_skill(path):
    text = path.read_text(encoding="utf8")
    snippet = registry.skill_instructions()
    if "<!-- MMA2:BEGIN -->" in text:
        start = text.index("<!-- MMA2:BEGIN -->")
        end = text.index("<!-- MMA2:END -->", start) + len("<!-- MMA2:END -->")
        updated = text[:start] + snippet + text[end:]
    else:
        if not text.startswith("---\n"):
            raise ValueError(f"Missing front matter in {path}")
        front, body = text.split("\n---\n", 1)
        updated = front + "\n---\n\n" + snippet + "\n\n" + body.lstrip("\n")
    if text != updated:
        path.write_text(updated, encoding="utf8", newline="\n")

if __name__ == "__main__":
    for _, folder in installer.iter_pack_skills()[1]:
        update_skill(folder / "SKILL.md")
    (root/"CAPABILITIES.md").write_text(registry.markdown(), encoding="utf8", newline="\n")
