import os
import uuid
from django.conf import settings
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

MAX_UPLOAD_SIZE_BYTES = 10 * 1024 * 1024  # 10 MB

MIME_TO_EXT = {
    'image/jpeg': 'jpg',
    'image/png': 'png',
    'image/webp': 'webp',
    'image/gif': 'gif',
    'video/mp4': 'mp4',
    'video/webm': 'webm',
}

ALLOWED_UPLOAD_EXTENSIONS = set(MIME_TO_EXT.values()) | {'jpeg'}


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def get_upload_signature(request):
    """
    Returns an upload endpoint indicator for clients that request signature.
    Clients can directly POST to /api/upload.
    """
    mime_type = request.GET.get('type', 'image/jpeg').lower().strip()
    if mime_type not in MIME_TO_EXT:
        return Response({'success': False, 'message': 'Unsupported file type'}, status=400)

    ext = MIME_TO_EXT[mime_type]
    key = f"uploads/{uuid.uuid4().hex}.{ext}"
    return Response({
        'success': True,
        'uploadUrl': '/api/upload',
        'publicUrl': f"{settings.MEDIA_URL}{key}",
        'key': key
    })


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def upload_files(request):
    files = request.FILES.getlist('images')
    if not files:
        # Check single file upload fallback
        single_file = request.FILES.get('image') or request.FILES.get('file')
        if single_file:
            files = [single_file]

    if not files:
        return Response({'success': False, 'message': 'No files uploaded'}, status=400)

    for f in files:
        ext = f.name.rsplit('.', 1)[-1].lower() if '.' in f.name else ''
        content_type = (getattr(f, 'content_type', '') or '').lower().strip()
        if ext not in ALLOWED_UPLOAD_EXTENSIONS or content_type not in MIME_TO_EXT:
            return Response(
                {'success': False, 'message': f'Unsupported file type: {f.name}'},
                status=400,
            )
        if f.size > MAX_UPLOAD_SIZE_BYTES:
            return Response(
                {'success': False, 'message': f'File exceeds 10 MB limit: {f.name}'},
                status=400,
            )

    upload_dir = os.path.join(settings.MEDIA_ROOT, 'uploads')
    os.makedirs(upload_dir, exist_ok=True)

    uploaded = []
    for f in files:
        ext = f.name.rsplit('.', 1)[-1].lower()
        filename = f"{uuid.uuid4().hex}.{ext}"
        filepath = os.path.join(upload_dir, filename)

        with open(filepath, 'wb+') as destination:
            for chunk in f.chunks():
                destination.write(chunk)

        content_type = (getattr(f, 'content_type', '') or '').lower().strip()
        relative_url = f"{settings.MEDIA_URL}uploads/{filename}"
        full_url = request.build_absolute_uri(relative_url)

        uploaded.append({
            'url': full_url,
            'publicId': f"uploads/{filename}",
            'type': 'video' if content_type.startswith('video/') else 'image'
        })

    return Response({'success': True, 'files': uploaded})
