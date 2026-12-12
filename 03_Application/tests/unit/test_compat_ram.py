"""TC-U-13, 14, 15, 19: RAM uyumluluğu ve karar önceliği (sentetik cihaz/ürün)."""

import pytest

from app.domain.compat.cpu import check_cpu
from app.domain.compat.engine import check_compatibility
from app.domain.compat.gpu import check_gpu
from app.domain.compat.ram import check_ram
from app.domain.compat.results import Verdict
from app.domain.compat.ssd import check_ssd

C, X, U = Verdict.COMPATIBLE, Verdict.INCOMPATIBLE, Verdict.UNCERTAIN


def device(**override):
    """Cihaz A: DDR4 SO-DIMM, azami 32 GB, 2 boş yuva."""
    base = {
        "ram_generation": "DDR4",
        "ram_form_factor": "SO-DIMM",
        "ram_slots_total": 2,
        "ram_soldered_gb": 0,
        "ram_max_gb": 32,
        "cfg_ram_installed_gb": 0,
        "cfg_ram_slots_free": 2,
    }
    return {**base, **override}


def module(**override):
    base = {
        "ram_generation": "DDR4",
        "ram_form_factor": "SO-DIMM",
        "module_capacity_gb": 16,
        "modules_in_pack": 1,
        "speed_mts": 3200,
    }
    return {**base, **override}


@pytest.mark.tc("TC-U-13")
@pytest.mark.req("FR-13", "BR-10")
@pytest.mark.level("unit")
def test_ram_basic_rules_r0_to_r4():
    ok = check_ram(device(), module(), packs=2)  # 2 × 16 = 32 GB
    assert ok.verdict is C and ok.reasons

    cases = [
        (device(), module(ram_generation="DDR5"), 2, "RAM_TYPE_MISMATCH"),
        (device(), module(ram_form_factor="DIMM"), 2, "RAM_FORM_MISMATCH"),
        (device(), module(module_capacity_gb=32), 2, "RAM_TOTAL_EXCEEDS_MAX"),  # 64 > 32
        (device(cfg_ram_slots_free=1), module(), 2, "RAM_SLOTS_INSUFFICIENT"),
        (device(ram_form_factor="soldered"), module(), 1, "RAM_NOT_UPGRADEABLE"),
        (device(ram_slots_total=0), module(), 1, "RAM_NOT_UPGRADEABLE"),
    ]
    for dev, prod, packs, code in cases:
        result = check_ram(dev, prod, packs=packs)
        assert result.verdict is X
        assert code in result.conflicts
        assert result.reasons and all(result.reasons)  # her uyumsuzlukta gerekçe metni

    # LPDDR ↔ DDR farklı nesildir
    assert check_ram(device(), module(ram_generation="LPDDR4X")).verdict is X
    # sınır: lehimli 8 + 32 = 40 uyumlu; 41 uyumsuz (ram_max_gb lehimli dahil toplam)
    soldered = device(ram_soldered_gb=8, ram_max_gb=40, ram_slots_total=1, cfg_ram_slots_free=1)
    assert check_ram(soldered, module(module_capacity_gb=32)).verdict is C
    assert check_ram(soldered, module(module_capacity_gb=33)).verdict is X
    # kit: 1 paket = 2 modül; takılı modül korunur (ekle) veya çıkarılır (değiştir)
    kit = module(modules_in_pack=2)
    assert check_ram(device(), kit, packs=1).verdict is C
    full = device(cfg_ram_installed_gb=16, cfg_ram_slots_free=1)
    assert check_ram(full, kit, packs=1, mode="add").verdict is X  # 16 + 32 > 32 ve 2 > 1 yuva
    assert check_ram(full, kit, packs=1, mode="replace").verdict is C
    with pytest.raises(ValueError):
        check_ram(device(), module(), mode="foo")


@pytest.mark.tc("TC-U-14")
@pytest.mark.req("FR-13")
@pytest.mark.level("unit")
def test_different_speed_is_compatible_with_note_only():
    slow = device(ram_speeds_mts="2400;2666")
    result = check_ram(slow, module(speed_mts=3200), packs=2)
    assert result.verdict is C
    assert any("profil" in note for note in result.notes)
    # profil listesinde olan hız: not yok
    assert check_ram(slow, module(speed_mts=2666), packs=2).notes == ()
    # cihazın hız profili yoksa not da yok, karar değişmez
    no_profile = check_ram(device(), module(speed_mts=3200), packs=2)
    assert no_profile.verdict is C and no_profile.notes == ()


@pytest.mark.tc("TC-U-15")
@pytest.mark.req("FR-10", "FR-13", "BR-13")
@pytest.mark.level("unit")
def test_missing_critical_ram_field_is_uncertain_never_guessed():
    for field in ("cfg_ram_slots_free", "ram_max_gb", "ram_soldered_gb"):
        result = check_ram(device(**{field: None}), module(), packs=2)
        assert result.verdict is U
        assert f"device.{field}" in result.missing_fields
        assert not result.conflicts
    assert check_ram(device(ram_max_gb="null"), module()).verdict is U  # "null" = bilinmiyor
    assert check_ram(device(), module(modules_in_pack=None)).verdict is U
    assert (
        "product.modules_in_pack"
        in check_ram(device(), module(modules_in_pack=None)).missing_fields
    )
    # cihaz D: model bilinmiyor
    unknown = check_compatibility("RAM", None, module())
    assert unknown.verdict is U and "device_model" in unknown.missing_fields
    assert "cihaz modelini seçin" in unknown.reasons[0]

    # motor: kategoriye göre yönlendirme ve bilinmeyen kategori/kural
    slots = {"storage_slots": [{"interface": "SATA", "form_factors": ["2.5in"]}]}
    nvme = {"ssd_interface": "NVMe", "ssd_form_factor": "M.2 2280"}
    cpu_dev, cpu_prod = {"cpu_socket": "LGA1700"}, {"cpu_socket": "LGA1700"}
    gpu_dev, gpu_prod = {"gpu_upgradeable": False}, {}
    assert check_compatibility("RAM", device(), module(), packs=2) == check_ram(
        device(), module(), 2
    )
    assert check_compatibility("SSD", slots, nvme) == check_ssd(slots, nvme)
    assert check_compatibility(
        "CPU", cpu_dev, cpu_prod, product_key=1, support={1: None}
    ) == check_cpu(cpu_dev, cpu_prod, 1, {1: None})
    assert check_compatibility("GPU", gpu_dev, gpu_prod) == check_gpu(gpu_dev, gpu_prod)
    other = check_compatibility("OTHER", device(), {})
    assert other.verdict is U and "compat_rule" in other.missing_fields  # kural yok → BELİRSİZ
    with pytest.raises(ValueError):
        check_compatibility("TOASTER", device(), {})


@pytest.mark.tc("TC-U-19")
@pytest.mark.req("FR-13", "BR-10")
@pytest.mark.level("unit")
def test_conflict_beats_missing_and_missing_is_still_listed():
    result = check_ram(device(ram_slots_total=None), module(ram_generation="DDR5"))
    assert result.verdict is X  # BELİRSİZ değil
    assert "RAM_TYPE_MISMATCH" in result.conflicts
    assert "device.ram_slots_total" in result.missing_fields


@pytest.mark.supporting("cihaz hız alanı tek sayı girilse de motor çökmez (yönetici girişi)")
def test_scalar_speed_field_does_not_crash_the_engine():
    from app.domain.compat.parsing import as_list

    assert as_list(3200) == ["3200"] and as_list([3200, 3600]) == ["3200", "3600"]
    assert as_list("3200;3600") == ["3200", "3600"] and as_list(None) is None
