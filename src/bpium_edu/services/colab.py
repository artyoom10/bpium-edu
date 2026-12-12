"""Manual Colab exchange, bound to the reviewed public seed in migration 005."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from bpium_edu.schemas.review import NewDraft, ReviewTarget

# private.material_hash of the three deterministic seed topics. Recheck on content updates.
PUBLIC_MATERIALS = {
    "catalogs": "286f0467ae17acc894ea86b6d7ae6bb5ad0ff3eec6a62deb3833b9497eac8a20",
    "fields": "d74c5963c65a286ea8dd127ab7723dc0f73cbecced6a91d25806cbac558e7287",
    "relations": "ccd10f626ab01dadb061180c08c9d6c175f0bb244a80059139d1aa71c6f38320",
}


class ColabResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    job: str = Field(pattern=r"^(catalogs|fields|relations):[1-5]:[a-f0-9]{64}$")
    raw: str = Field(min_length=1, max_length=12000, pattern=r"\S")
    model: Literal["Qwen/Qwen2.5-1.5B-Instruct"]
    revision: Literal["989aa7980e4cf806f80c7fef2b1adb7bc71aa306"]
    prompt_version: Literal["bpium-mcq-v2"]

    def draft(self, targets: list[ReviewTarget]) -> NewDraft | None:
        code, difficulty, digest = self.job.split(":")
        for target in targets:
            if target.code == code and target.material_hash == digest == PUBLIC_MATERIALS[code]:
                return NewDraft(
                    competency_id=target.competency_id,
                    material_hash=digest,
                    raw=self.raw,
                    model=self.model,
                    revision=self.revision,
                    prompt_version=self.prompt_version,
                    difficulty=int(difficulty),
                )
        return None
