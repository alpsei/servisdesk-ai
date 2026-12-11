"""Servis katmanı hataları (alan kuralı ihlalleri domain.errors içindedir)."""


class ServiceError(Exception):
    """Servis katmanı hatalarının tabanı."""


class NotFoundError(ServiceError):
    """Kayıt yok veya kimlik biçimi geçersiz."""


class ForbiddenError(ServiceError):
    """Kullanıcının bu işlem/kayıt için yetkisi yok (403)."""
