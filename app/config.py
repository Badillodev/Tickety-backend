import json
import os
from decimal import Decimal, InvalidOperation
from pathlib import Path
from dotenv import load_dotenv

CONFIG_DIR = Path(__file__).parent.parent
CONFIG_FILE = CONFIG_DIR / "config.local.json"
load_dotenv(CONFIG_DIR / ".env")

def load_config():
    """Carga la configuración desde el archivo local JSON"""
    config_secret = os.getenv('BACKEND_CONFIG')
    if config_secret:
        from google.cloud import secretmanager

        client = secretmanager.SecretManagerServiceClient()
        return json.loads(
            client.access_secret_version(name=config_secret).payload.data.decode('utf-8')
        )

    if not CONFIG_FILE.exists():
        return {}
    
    with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
        return json.load(f)

config = load_config()

# Credenciales de base de datos
# Local database connection (commented/unused in production):
# DATABASE_URL = "mysql+pymysql://root:password@localhost:3306/tickety"
DATABASE_URL = os.getenv('DATABASE_URL', config.get('DATABASE_URL', 'sqlite:///./tickety.db'))

if DATABASE_URL.startswith('projects/'):
    from google.cloud import secretmanager

    client = secretmanager.SecretManagerServiceClient()
    DATABASE_URL = client.access_secret_version(name=DATABASE_URL).payload.data.decode('utf-8')

# Otras configuraciones
DEBUG = config.get('debug', False)
ENVIRONMENT = os.getenv('ENVIRONMENT') or config.get('environment', 'production')

GOOGLE_CLIENT_ID = os.getenv('GOOGLE_CLIENT_ID', config.get('GOOGLE_CLIENT_ID', ''))
JWT_SECRET = os.getenv('JWT_SECRET', config.get('JWT_SECRET', ''))
FRONTEND_URL = os.getenv('FRONTEND_URL', config.get('FRONTEND_URL', ''))
EVENT_IMAGES_BUCKET = os.getenv('EVENT_IMAGES_BUCKET', config.get('EVENT_IMAGES_BUCKET', 'tickety-images'))
STRIPE_SECRET_KEY = os.getenv('STRIPE_SECRET_KEY', config.get('STRIPE_SECRET_KEY', ''))
STRIPE_PUBLISHABLE_KEY = os.getenv(
    'STRIPE_PUBLISHABLE_KEY',
    config.get('STRIPE_PUBLISHABLE_KEY', '')
)
STRIPE_DEVELOPMENT_PRICE = float(os.getenv(
    'STRIPE_DEVELOPMENT_PRICE',
    config.get('STRIPE_DEVELOPMENT_PRICE', 0.50)
))
STRIPE_CURRENCY = os.getenv('STRIPE_CURRENCY', config.get('STRIPE_CURRENCY', 'eur'))
try:
    STRIPE_PLATFORM_FEE_PERCENT = Decimal(str(os.getenv(
        'STRIPE_PLATFORM_FEE_PERCENT',
        config.get('STRIPE_PLATFORM_FEE_PERCENT', '5')
    )))
except InvalidOperation as exc:
    raise ValueError('STRIPE_PLATFORM_FEE_PERCENT debe ser un número válido') from exc

if not Decimal('0') <= STRIPE_PLATFORM_FEE_PERCENT <= Decimal('100'):
    raise ValueError('STRIPE_PLATFORM_FEE_PERCENT debe estar entre 0 y 100')

if ENVIRONMENT.lower() in {'development', 'dev', 'local'} and STRIPE_SECRET_KEY.startswith('sk_live_'):
    raise ValueError('No se puede usar una clave Stripe live en un entorno de desarrollo')
JWT_ALGORITHM = config.get('JWT_ALGORITHM', '')

# print(f"[CONFIG] Entorno: {ENVIRONMENT}")
# print(f"[CONFIG] Debug: {DEBUG}")
# print(f"[CONFIG] DATABASE_URL: {DATABASE_URL}")
# print(f"[CONFIG] GOOGLE_CLIENT_ID: {GOOGLE_CLIENT_ID}")
# print(f"[CONFIG] JWT_SECRET: {'*' * len(JWT_SECRET)}")
# print(f"[CONFIG] FRONTEND_URL: {FRONTEND_URL}")
# print(f"[CONFIG] STRIPE_SECRET_KEY: {'*' * len(STRIPE_SECRET_KEY)}")
# print(f"[CONFIG] JWT_ALGORITHM: {JWT_ALGORITHM}")