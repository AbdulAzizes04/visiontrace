import os
import re
from typing import Optional
from app.core.config import settings

def to_web_url(path: Optional[str]) -> Optional[str]:
    """
    Converts any local filesystem path on disk to a valid HTTP URL.
    Works seamlessly with static mounts: /outputs, /storage, /sample_inputs.
    """
    if not path:
        return None

    norm = str(path).replace("\\", "/")
    # Collapse multiple slashes into single slash
    norm = re.sub(r'/+', '/', norm)

    if norm.startswith("http://") or norm.startswith("https://"):
        return norm

    # Check for mounted static prefixes anywhere in path
    for prefix in ["/outputs/", "/storage/", "/sample_inputs/"]:
        if prefix in norm:
            res = norm[norm.index(prefix):]
            return re.sub(r'/+', '/', res)
        if norm.startswith(prefix.lstrip("/")):
            res = "/" + norm
            return re.sub(r'/+', '/', res)

    # Check if absolute path starts with project BASE_DIR
    base_norm = re.sub(r'/+', '/', str(settings.BASE_DIR).replace("\\", "/").rstrip("/"))
    if norm.startswith(base_norm):
        rel = norm[len(base_norm):].lstrip("/")
        res = f"/{rel}"
        return re.sub(r'/+', '/', res)

    # Check if file exists in outputs or storage
    fname = os.path.basename(norm)
    possible_subdirs = [
        "outputs/investigations/investigation_001/processed_video/crops",
        "storage/crops",
        "storage/frames",
        "sample_inputs/suspects",
    ]
    for sub in possible_subdirs:
        candidate = os.path.join(settings.BASE_DIR, sub, fname)
        if os.path.exists(candidate):
            return f"/{sub}/{fname}".replace("\\", "/")

    return f"/storage/crops/{fname}"


