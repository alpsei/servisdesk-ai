"""TC-U-17 (CPU) ve TC-U-18 (GPU): sentetik cihaz/ürün verisi."""

import pytest

from app.domain.compat.cpu import check_cpu
from app.domain.compat.gpu import check_gpu
from app.domain.compat.parsing import compare_bios, parse_bios, parse_connectors
from app.domain.compat.results import Verdict

C, X, U = Verdict.COMPATIBLE, Verdict.INCOMPATIBLE, Verdict.UNCERTAIN


@pytest.mark.tc("TC-U-17")
@pytest.mark.req("FR-13")
@pytest.mark.level("unit")
def test_cpu_socket_support_list_and_bios_rules():
    desktop = {"cpu_socket": "LGA1700", "bios_version_installed": "1205"}
    listed = {1: "1205", 2: "1205", 3: "1205"}
    lga = {"cpu_socket": "LGA1700"}

    assert check_cpu(desktop, lga, 1, listed).verdict is C  # kurulu = en düşük BIOS
    not_listed = check_cpu(desktop, lga, 9, listed)
    assert not_listed.verdict is X and "CPU_NOT_IN_SUPPORT_LIST" in not_listed.conflicts
    assert "CPU_SOCKET_MISMATCH" in check_cpu(desktop, {"cpu_socket": "AM5"}, 1, listed).conflicts

    no_list = check_cpu(desktop, lga, 1, {})  # cihaz için hiç satır yok
    assert no_list.verdict is U and "device_cpu_support" in no_list.missing_fields

    old_bios = check_cpu(desktop, lga, 1, {1: "1300"})
    assert old_bios.verdict is X and "BIOS güncellemesi gerekir" in old_bios.reasons[0]
    unknown_installed = check_cpu({"cpu_socket": "LGA1700"}, lga, 1, {1: "1300"})
    assert unknown_installed.verdict is U
    assert "device.bios_version_installed" in unknown_installed.missing_fields
    no_min = check_cpu(desktop, lga, 1, {1: None})  # en düşük BIOS kayıtlı değil
    assert no_min.verdict is C and "BIOS koşulu kayıtlı değil." in no_min.notes
    assert check_cpu(desktop, lga, 1, {1: "F.20"}).verdict is U  # ayrıştırılamayan sürüm
    broken = {"cpu_socket": "LGA1700", "bios_version_installed": "F.20"}
    assert check_cpu(broken, lga, 1, {1: "1205"}).verdict is U

    laptop = check_cpu({"cpu_socket": "yok"}, lga, 1, listed)
    assert laptop.verdict is X and "CPU_NOT_UPGRADEABLE" in laptop.conflicts
    assert check_cpu({"cpu_socket": None}, lga, 1, listed).verdict is U

    # çelişki + eksik birlikte: UYUMSUZ, eksik de listelenir
    both = check_cpu(desktop, {"cpu_socket": "AM5"}, 1, {})
    assert both.verdict is X and "device_cpu_support" in both.missing_fields

    # BIOS sürümleri sayısal karşılaştırılır (metin sırası değil)
    assert parse_bios("1205") == (1205,) and parse_bios("v1.10.3") == (1, 10, 3)
    assert parse_bios("F.20") is None and parse_bios(None) is None
    assert compare_bios(parse_bios("1.10"), parse_bios("1.9")) == 1
    assert compare_bios(parse_bios("1.2"), parse_bios("1.2.0")) == 0
    newer = {"cpu_socket": "LGA1700", "bios_version_installed": "1.10"}
    assert check_cpu(newer, lga, 1, {1: "1.9"}).verdict is C


def gpu_device(**override):
    base = {
        "gpu_upgradeable": True,
        "pcie_x16_gen": "PCIe 4.0 x16",
        "psu_watt": 750,
        "psu_pcie_connectors": "8-pin (6+2) x3;12V-2x6 x1",
        "case_max_gpu_length_mm": 350,
    }
    return {**base, **override}


def card(**override):
    base = {
        "gpu_pcie": "PCIe 4.0 x16",
        "card_length_mm": 350,
        "power_connectors": "8-pin x2",
        "recommended_psu_w": 750,
    }
    return {**base, **override}


@pytest.mark.tc("TC-U-18")
@pytest.mark.req("FR-13")
@pytest.mark.level("unit")
def test_gpu_upgradeable_pcie_psu_connector_case():
    ok = check_gpu(gpu_device(), card())
    assert ok.verdict is C  # uzunluk = azami, PSU = önerilen: sınırda kabul

    laptop = check_gpu(gpu_device(gpu_upgradeable=False), card(card_length_mm=999))
    assert laptop.verdict is X and laptop.conflicts == ("GPU_NOT_UPGRADEABLE",)

    assert "GPU_TOO_LONG" in check_gpu(gpu_device(), card(card_length_mm=351)).conflicts
    assert "GPU_PSU_TOO_SMALL" in check_gpu(gpu_device(), card(recommended_psu_w=751)).conflicts
    assert "GPU_NO_PCIE_SLOT" in check_gpu(gpu_device(pcie_x16_gen="yok"), card()).conflicts

    # konnektör: 16-pin ister, cihazda yalnız 8-pin var (adaptör yok sayılır)
    only_8pin = gpu_device(psu_pcie_connectors="8-pin x2")
    assert (
        "GPU_CONNECTOR_MISSING"
        in check_gpu(only_8pin, card(power_connectors="16-pin x1")).conflicts
    )
    assert check_gpu(gpu_device(), card(power_connectors="12V-2x6 x1")).verdict is C
    assert check_gpu(gpu_device(), card(power_connectors="8-pin x4")).verdict is X  # 3 < 4

    # null alanlar → BELİRSİZ
    for dev, prod, field in [
        (gpu_device(psu_watt=None), card(), "device.psu_watt"),
        (gpu_device(), card(power_connectors=None), "product.power_connectors"),
        (gpu_device(pcie_x16_gen=None), card(), "device.pcie_x16_gen"),
        (gpu_device(), card(card_length_mm=None), "product.card_length_mm"),
    ]:
        result = check_gpu(dev, prod)
        assert result.verdict is U and field in result.missing_fields
    assert check_gpu(gpu_device(gpu_upgradeable=None), card()).verdict is U

    # PCIe nesil farkı çelişki değil, not
    faster = check_gpu(gpu_device(), card(gpu_pcie="PCIe 5.0 x16"))
    assert faster.verdict is C and any("PCIe" in n for n in faster.notes)
    # çelişki + eksik: UYUMSUZ
    assert check_gpu(gpu_device(psu_watt=None), card(card_length_mm=400)).verdict is X

    # güç konnektörü ayrıştırma: 12V-2x6 ≡ 16-pin, "(6+2)" atılır
    assert parse_connectors("8-pin (6+2) x3;12V-2x6 x1") == {"8-pin": 3, "16-pin": 1}
    assert parse_connectors("12VHPWR x1;16-pin x1") == {"16-pin": 2}
    assert parse_connectors("yok") == {}
    assert parse_connectors("saçma") is None and parse_connectors(None) is None
