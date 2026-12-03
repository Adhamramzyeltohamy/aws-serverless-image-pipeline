import json, uuid, boto3
from botocore.config import Config

s3 = boto3.client(
    's3',
    region_name='us-east-1',
    config=Config(signature_version='s3v4')
)
BUCKET_NAME = 'adham-img-source-2026'

def lambda_handler(event, context):
    body = json.loads(event.get('body') or '{}')
    ext = body.get('extension', 'jpg').lstrip('.').lower()
    content_type = 'image/png' if ext == 'png' else 'image/jpeg'
    image_id = f"{uuid.uuid4()}.{ext}"
    
    url = s3.generate_presigned_url(
        ClientMethod='put_object',
        Params={
            'Bucket': BUCKET_NAME,
            'Key': image_id,
            'ContentType': content_type
        },
        ExpiresIn=300
    )
    return {
        'statusCode': 200,
        'headers': {
            'Content-Type': 'application/json',
            'Access-Control-Allow-Origin': '*',
            'Access-Control-Allow-Headers': 'Content-Type',
            'Access-Control-Allow-Methods': 'OPTIONS,POST'
        },
        'body': json.dumps({
            'image_id': image_id,
            'upload_url': url,
            'content_type': content_type
        })
    }