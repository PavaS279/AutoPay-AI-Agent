from pathlib import Path

from backend.config import BASE_DIR


class ConnectionService:
    ENV_PATH = BASE_DIR / ".env"

    @classmethod
    def read_env(cls) -> dict[str, str]:
        values: dict[str, str] = {}
        if not cls.ENV_PATH.exists():
            return values

        for raw_line in cls.ENV_PATH.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip()
        return values

    @classmethod
    def upsert_env(cls, updates: dict[str, str]) -> None:
        lines: list[str] = []
        existing = {}
        if cls.ENV_PATH.exists():
            lines = cls.ENV_PATH.read_text(encoding="utf-8").splitlines()

        for idx, raw_line in enumerate(lines):
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key = line.split("=", 1)[0].strip()
            existing[key] = idx

        for key, value in updates.items():
            entry = f"{key}={value}"
            if key in existing:
                lines[existing[key]] = entry
            else:
                lines.append(entry)

        cls.ENV_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")

    @staticmethod
    def mask_secret(value: str) -> str:
        if not value:
            return ""
        if len(value) <= 8:
            return "*" * len(value)
        return f"{value[:4]}...{value[-4:]}"
