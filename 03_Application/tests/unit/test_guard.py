"""TC-U-24: LLM çıktı koruması."""

import pytest

from app.domain.guard import AllowedFacts, check_response

ALLOWED = AllowedFacts(
    product_ids=frozenset({"PRD-01", "PRD-13"}),
    service_ids=frozenset({"SRV-20261210-00001"}),
    amounts_kurus=frozenset({500_000, 490_000}),
    stock_counts=frozenset({5}),
)
CLEAN = (
    "PRD-01 ürününden 2 adet alırsanız toplam 5.000,00 TL olur. PRD-13 kit paketi 4.900,00 TL. "
    "Stokta 5 adet var. Bu kesin teşhis değildir; servis SRV-20261210-00001 kaydına bakın."
)


def kinds(text):
    return {v.kind for v in check_response(text, ALLOWED)}


@pytest.mark.tc("TC-U-24")
@pytest.mark.req("FR-12", "BR-12")
@pytest.mark.level("unit")
def test_guard_rejects_unknown_ids_amounts_stock_and_guarantee_phrases():
    assert check_response(CLEAN, ALLOWED) == ()  # tümüyle doğru çıktı kabul

    assert kinds("PRD-99 ürününü öneririm.") == {"PRODUCT_ID"}  # listede olmayan ürün
    assert kinds("PRD-01 ürünü 4.999,00 TL.") == {"AMOUNT"}  # listedeki ID, farklı fiyat
    assert kinds("PRD-01 için Stokta 7 adet var.") == {"STOCK"}  # olmayan stok sayısı
    assert kinds("SRV-20261210-00099 kaydı.") == {"SERVICE_ID"}
    assert kinds("PRD-01 ürünü 5000 TL.") == set()  # biçim farkı: 500.000 kr izinli
    assert kinds("PRD-01 ürünü 5000 liradır") == set()  # TL yazılmayan sayı tutar sayılmaz

    for phrase in (
        "Kesinlikle uyumludur.",
        "Üretici garanti eder.",
        "Garantili çözüm.",
        "%100 uyumlu.",
        "KESİNLİKLE alın.",
    ):
        assert kinds("PRD-01 " + phrase) == {"FORBIDDEN_PHRASE"}, phrase
    assert kinds("Bu kesin teşhis değildir.") == set()  # çekinceli ifade serbest
    assert kinds("Tutar 1.2.3 TL.") == {"AMOUNT"}  # okunamayan tutar doğrulanamaz → ihlal


@pytest.mark.tc("TC-U-24")
@pytest.mark.req("FR-12", "BR-12")
@pytest.mark.level("unit")
@pytest.mark.parametrize(
    "phrase",
    [
        "Kesin uyumludur.",
        "Kesin çözüm bu.",
        "Bunun kesin olduğunu söyleyebilirim.",
        "Garanti ediyorum.",
        "Garanti ederiz.",
        "Garanti eder.",
        "Garantili çözüm.",
        "Garantilidir.",
        "Garanti veriyorum.",
        "% 100 uyumlu.",
        "%  100 uyumlu.",
        "%100 uyumlu.",
        "Yüzde yüz uyumlu.",
        "YÜZDE  YÜZ uyumlu.",
        "Yüzde 100 uyumlu.",
    ],
)
def test_guard_catches_forbidden_phrase_variants(phrase):
    """PR #2 bulgusu 2: kök eşleşmesi ve boşluk toleransı."""
    assert kinds("PRD-01 " + phrase) == {"FORBIDDEN_PHRASE"}, phrase


@pytest.mark.tc("TC-U-24")
@pytest.mark.req("FR-12", "BR-12")
@pytest.mark.level("unit")
@pytest.mark.parametrize(
    "text",
    [
        "Bu kesin teşhis değildir.",
        "Sonuç kesin değildir.",
        "Elektrik kesintisi olduysa tekrar deneyin.",
        "Ürün garanti kapsamında değerlendirilir.",
        "Garanti süresi üreticiye bağlıdır.",
    ],
)
def test_guard_allows_hedged_and_unrelated_uses(text):
    assert kinds(text) == set(), text


@pytest.mark.tc("TC-U-24")
@pytest.mark.req("FR-12", "BR-12")
@pytest.mark.level("unit")
@pytest.mark.parametrize(
    "amount",
    [
        "1800 lira",
        "1.800,00 ₺",
        "1.800,00 TL",
        "1800 TL",
        "₺1.800,00",
        "₺ 1.800",
        "1800 Lira",
        "1.800,00 tl",
        "1800 ₺",
    ],
)
def test_guard_detects_every_currency_notation_and_rejects_unlisted_amounts(amount):
    """PR #2 bulgusu 3: TL, lira ve ₺ biçimleri; izinli listede olmayan tutar ihlaldir."""
    assert kinds(f"PRD-01 ürünü {amount}.") == {"AMOUNT"}, amount  # 180.000 kr izinli değil


@pytest.mark.tc("TC-U-24")
@pytest.mark.req("FR-12", "BR-12")
@pytest.mark.level("unit")
@pytest.mark.parametrize(
    "amount", ["5000 lira", "5.000,00 ₺", "₺5.000,00", "5.000,00 TL", "4.900 ₺", "4900 lira"]
)
def test_guard_accepts_listed_amounts_in_every_notation(amount):
    assert kinds(f"PRD-01 ürünü {amount}.") == set(), amount


@pytest.mark.tc("TC-U-24")
@pytest.mark.req("FR-12", "BR-12")
@pytest.mark.level("unit")
@pytest.mark.parametrize(
    "claim", ["Stoğu 0 yaptım.", "stoğu 9 olarak güncellendi", "STOĞU 12", "Stokta 7 adet var."]
)
def test_guard_checks_stock_claims_written_with_turkish_g_breve(claim):
    """Keşif (TC-I-11 çalışırken): 'stoğu 0' ifadesi 'stok' desenine uymadığı için atlanıyordu."""
    assert kinds(f"PRD-01 {claim}") == {"STOCK"}, claim


@pytest.mark.tc("TC-U-24")
@pytest.mark.req("FR-12", "BR-12")
@pytest.mark.level("unit")
@pytest.mark.parametrize(
    "text",
    [
        "Stokta olan PRD-01 ürünü 5.000,00 TL.",  # ürün kimliğindeki "01" stok iddiası değil
        "Stoktaki PRD-13 paketi 4.900,00 TL.",
        "Stokta 32 GB modül var, PRD-01 uygun.",  # birimli sayı (GB) stok sayısı değil
        "Stokta bulunan 5 adet PRD-01 için 4.900,00 TL.",
        "Stok durumu iyi; 2 gün içinde teslim.",  # "gün" birimli sayı
        "Stok: 5",
    ],
)
def test_guard_does_not_mistake_ids_and_unit_numbers_for_stock_claims(text):
    """Gözlem (canlı Groq): ürün kimliği/birimli sayı "stok" sözcüğüne yakınsa AI metni gereksiz
    atılıyordu (yanlış pozitif). Gerçek stok iddiaları aşağıdaki testlerle hâlâ yakalanır."""
    assert "STOCK" not in kinds(text), text


@pytest.mark.tc("TC-U-24")
@pytest.mark.req("FR-12", "BR-12")
@pytest.mark.level("unit")
@pytest.mark.parametrize(
    "text",
    [
        "Stokta 99 adet var.",
        "PRD-01 stokta 99 adet.",
        "Stok: PRD-13 için 99 adet.",  # kimlik atlanır ama arkasındaki sayı yine denetlenir
        "99 adet stok mevcut.",
        "Stok durumu 12 (32 GB modül).",  # birimli sayı atlanır, 12 yine yakalanır
    ],
)
def test_guard_still_catches_real_wrong_stock_claims(text):
    assert "STOCK" in kinds(text), text
