from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base
from app.config import DATABASE_URL



if DATABASE_URL.startswith('mysql+pymysql://') and '/cloudsql/' in DATABASE_URL:
    import atexit
    from sqlalchemy.engine import make_url
    from google.cloud.sql.connector import Connector

    url = make_url(DATABASE_URL)
    socket_path = url.query.get('unix_socket', '')
    instance = socket_path.rsplit('/cloudsql/', 1)[-1] if '/cloudsql/' in socket_path else ''

    connector = Connector()

    def get_db_connection():
        return connector.connect(
            instance,
            'pymysql',
            user=url.username,
            password=url.password,
            db=url.database,
        )

    engine = create_engine('mysql+pymysql://', creator=get_db_connection, echo=True)
    atexit.register(connector.close)
else:
    engine = create_engine(DATABASE_URL, echo=True)

SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine
)

Base = declarative_base()


# 🔥 ESTO ES LO QUE TE FALTA
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()