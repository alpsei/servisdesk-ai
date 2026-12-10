"""TC-U-16: SSD uyumluluğu (protokol, biçim, M.2 anahtarı opsiyonel, kapasite)."""

import pytest

from app.domain.compat.results import Verdict
from app.domain.compat.ssd import check_ssd

C, X, U = Verdict.COMPATIBLE, Verdict.INCOMPATIBLE, Verdict.UNCERTAIN


def slot(interface="NVMe", forms=("M.2 2280",), key="M", **extra):
    return {
        "interface": interface,
        "form_factors": None if forms is None else list(forms),
        "m2_key": key,
        **extra,
    }


def ssd(interface="NVMe", form="M.2 2280", key="M", **extra):
    return {"ssd_interface": interface, "ssd_form_factor": form, "ssd_m2_key": key, **extra}


@pytest.mark.tc("TC-U-16")
@pytest.mark.req("FR-13")
@pytest.mark.level("unit")
def test_ssd_protocol_form_key_capacity_and_unknown_slots():
    sata_only = {"storage_slots": [slot("SATA", ["2.5in"], None)]}
    nvme_2242 = {"storage_slots": [slot("NVMe", ["M.2 2242"]), slot("NVMe", ["M.2 2242"])]}
    nvme_2280 = {"storage_slots": [slot()]}

    # protokol/biçim uyuşmazlıkları
    assert check_ssd(sata_only, ssd()).verdict is X
    assert "SSD_INTERFACE_MISMATCH" in check_ssd(sata_only, ssd()).conflicts
    assert check_ssd(nvme_2242, ssd(form="M.2 2230")).verdict is X
    assert check_ssd(nvme_2242, ssd("SATA", "2.5in", None)).verdict is X
    assert check_ssd(nvme_2242, ssd("SATA", "M.2 2242")).verdict is X  # NVMe yuvaya SATA M.2
    assert check_ssd(nvme_2242, ssd(form="M.2 2242")).verdict is C
    assert check_ssd({"storage_slots": [slot("SATA/NVMe", ["M.2 2280"])]}, ssd("SATA")).verdict is C

    # iki yuvalı cihazda ikinci yuva yeterli
    two = {"storage_slots": [slot("SATA", ["2.5in"], None), slot()]}
    assert check_ssd(two, ssd()).verdict is C

    # M.2 anahtarı: yalnız ikisi de biliniyorsa ve uyuşmuyorsa çelişki
    assert check_ssd(nvme_2280, ssd(key="M")).verdict is C
    assert check_ssd(nvme_2280, ssd(key="M")).notes == ()
    assert check_ssd(nvme_2280, ssd(key="B+M")).verdict is C
    assert check_ssd(nvme_2280, ssd(key="B")).verdict is X
    unknown_product_key = check_ssd(nvme_2280, ssd(key=None))
    assert (
        unknown_product_key.verdict is C
        and "M.2 anahtarı doğrulanamadı." in unknown_product_key.notes
    )
    unknown_slot_key = check_ssd({"storage_slots": [slot(key=None)]}, ssd())
    assert unknown_slot_key.verdict is C and unknown_slot_key.notes

    # kapasite (yuva azamisi biliniyorsa) ve PCIe nesli
    capped = {"storage_slots": [slot(max_gb=1000, pcie_gen=3)]}
    assert check_ssd(capped, ssd(capacity_gb=1000)).verdict is C
    assert check_ssd(capped, ssd(capacity_gb=2000)).verdict is X
    gen = check_ssd(capped, ssd(capacity_gb=500, ssd_pcie_gen=5))
    assert gen.verdict is C and any("PCIe" in n for n in gen.notes)  # çelişki değil, not

    # bilinmeyen yuva alanı → BELİRSİZ; başka yuva uyuyorsa UYUMLU
    assert check_ssd({"storage_slots": [slot(interface=None)]}, ssd()).verdict is U
    assert check_ssd({"storage_slots": [slot(forms=None)]}, ssd()).verdict is U
    assert check_ssd({"storage_slots": [slot(interface=None), slot()]}, ssd()).verdict is C
    mixed = {"storage_slots": [slot(interface=None), slot("SATA", ["2.5in"])]}
    assert check_ssd(mixed, ssd()).verdict is U  # çelişki kesinleşmedi
    assert check_ssd({}, ssd()).verdict is U
    assert "device.storage_slots" in check_ssd({}, ssd()).missing_fields
    assert check_ssd(nvme_2280, ssd(interface=None)).verdict is U
