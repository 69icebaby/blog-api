from decouple import config

SECRET_KEY = config("SECRET_KEY")
DEBUG = config("DEBUG", default=False, cast=bool)
BLOG_REDIS_URL = config("BLOG_REDIS_URL", default="redis://localhost:6379/0")

CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.redis.RedisCache",
        "LOCATION": BLOG_REDIS_URL,
    }
}
CELERY_BROKER_URL = BLOG_REDIS_URL
