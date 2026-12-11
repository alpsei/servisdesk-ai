"""Alan katmanı hataları. Mesajlar Türkçedir ve kullanıcıya gösterilebilir."""


class DomainError(ValueError):
    """Tüm alan kuralı ihlallerinin tabanı."""


class MoneyError(DomainError):
    """Geçersiz para değeri."""


class ValidationError(DomainError):
    """Girdi doğrulama hatası (arıza metni, adet, indirim, ...)."""


class StockError(DomainError):
    """Yetersiz stok."""


class TransitionError(DomainError):
    """Geçersiz durum geçişi veya kapalı kayıt."""
