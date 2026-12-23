import logging
import warnings
from io import BytesIO
from uuid import uuid4

from fastapi import HTTPException, UploadFile
from google.api_core.exceptions import GoogleAPIError
from google.auth.exceptions import GoogleAuthError
from google.cloud import storage
from PIL import Image, UnidentifiedImageError

from app.config import EVENT_IMAGES_BUCKET


logger = logging.getLogger(__name__)
MAX_IMAGE_BYTES = 5 * 1024 * 1024
IMAGE_FORMATS = {
    "JPEG": ("jpg", "image/jpeg"),
    "PNG": ("png", "image/png"),
    "GIF": ("gif", "image/gif"),
}


def upload_event_image(file: UploadFile) -> str:
    data = file.file.read(MAX_IMAGE_BYTES + 1)
    if len(data) > MAX_IMAGE_BYTES:
        raise HTTPException(status_code=413, detail="La imagen no puede superar 5 MB")

    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(BytesIO(data)) as image:
                image_format = image.format
                image.verify()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError, Image.DecompressionBombWarning):
        raise HTTPException(status_code=400, detail="La imagen no es válida")

    if image_format not in IMAGE_FORMATS:
        raise HTTPException(status_code=400, detail="Solo se admiten imágenes JPG, PNG o GIF")

    extension, content_type = IMAGE_FORMATS[image_format]
    object_name = f"events/{uuid4().hex}.{extension}"
    try:
        blob = storage.Client().bucket(EVENT_IMAGES_BUCKET).blob(object_name)
        blob.upload_from_file(BytesIO(data), content_type=content_type, if_generation_match=0, timeout=30)
    except (GoogleAPIError, GoogleAuthError, OSError):
        logger.exception("Could not upload event image")
        raise HTTPException(status_code=503, detail="No se ha podido subir la imagen")

    return f"https://storage.googleapis.com/{EVENT_IMAGES_BUCKET}/{object_name}"
