"""Seed: katalog + 20 hesap + 50 sentetik geçmiş (seed_requirements.md). Seed'e bağımlı olmayan
birim testlerle karıştırılmaz. Test_Cases.xlsx'te seed için TC yok; `supporting` işaretli."""

import io
import json
import logging
from copy import deepcopy

import pytest
from sqlalchemy import func, select

from app.cli import main as cli_main
from app.models import (
    Customer,
    DeviceCpuSupport,
    DeviceModel,
    Product,
    Quote,
    ServiceRequest,
    User,
)
from app.security import verify_password
from app.services.seed import CATALOG_PATH, load_catalog, seed_database
from app.services.stats import analyze_similar_faults

pytestmark = [
    pytest.mark.supporting("seed için Test_Cases.xlsx'te TC yok"),
    pytest.mark.level("integration"),
]


def count(app, model, *where):
    with app.state.session_factory() as db:
        return db.scalar(select(func.count()).select_from(model).where(*where))


def test_seed_matches_required_quantities(app, seeded):
    assert count(app, DeviceModel) == 10 and count(app, Product) == 40
    with app.state.session_factory() as db:
        per_category = dict(
            db.execute(select(Product.category, func.count()).group_by(Product.category)).all()
        )
        per_role = dict(db.execute(select(User.role, func.count()).group_by(User.role)).all())
    assert per_category == {"RAM": 14, "SSD": 12, "CPU": 7, "GPU": 7}
    assert per_role == {"ADMIN": 2, "TECHNICIAN": 5, "CUSTOMER": 13}
    assert count(app, Customer) == 13
    assert count(app, ServiceRequest, ServiceRequest.is_synthetic.is_(True)) == 51  # 50 + 1 teklif
    assert count(app, ServiceRequest, ServiceRequest.status != "AWAITING_APPROVAL") == 50
    assert count(app, DeviceCpuSupport) == 8  # DEV-06: 3, DEV-07: 2, DEV-08: 3


def test_stock_variety_and_budget_boundary_data(app, seeded):
    with app.state.session_factory() as db:
        stocks = [p.stock for p in db.scalars(select(Product))]
        by_code = {p.code: p for p in db.scalars(select(Product))}
    assert (stocks.count(0), stocks.count(1), stocks.count(2)) == (3, 3, 10)
    assert 2 * by_code["PRD-01"].price_kurus == 500_000  # tam 5.000,00 TL
    assert 2 * by_code["PRD-03"].price_kurus == 500_100  # 5.001,00 TL
    assert by_code["PRD-04"].stock == 1


def test_seed_is_idempotent_and_does_not_regenerate_passwords(app, seeded):
    snapshot = {
        m.__tablename__: count(app, m)
        for m in (User, Customer, DeviceModel, Product, DeviceCpuSupport, ServiceRequest, Quote)
    }
    with app.state.session_factory() as db:
        hashes = dict(db.execute(select(User.email, User.password_hash)).all())
    again = seed_database(app.state.write_session_factory)
    assert again.credentials == [] and again.users_added == 0 and again.services_added == 0
    assert again.products_added == again.devices_added == again.cpu_support_added == 0
    assert snapshot == {
        m.__tablename__: count(app, m)
        for m in (User, Customer, DeviceModel, Product, DeviceCpuSupport, ServiceRequest, Quote)
    }
    with app.state.session_factory() as db:
        assert dict(db.execute(select(User.email, User.password_hash)).all()) == hashes


def test_rerun_does_not_overwrite_admin_price_or_stock_edits(app, seeded):
    with app.state.session_factory() as db:
        db.scalars(select(Product).where(Product.code == "PRD-01")).one().price_kurus = 123_456
        db.commit()
    seed_database(app.state.write_session_factory)
    with app.state.session_factory() as db:
        assert (
            db.scalars(select(Product).where(Product.code == "PRD-01")).one().price_kurus == 123_456
        )


def test_generated_passwords_work_and_are_stored_only_as_hashes(app, seeded):
    assert len(seeded.result.credentials) == 20
    assert len({c.password for c in seeded.result.credentials}) == 20  # her hesaba ayrı parola
    with app.state.session_factory() as db:
        users = {u.email: u for u in db.scalars(select(User))}
    for cred in seeded.result.credentials:
        user = users[cred.email]
        assert verify_password(user.password_hash, cred.password)
        assert cred.password not in user.password_hash and cred.password != user.password_hash


def test_exactly_one_customer_starts_with_temporary_password(app, seeded):
    with app.state.session_factory() as db:
        flagged = db.scalars(select(User).where(User.must_change_password.is_(True))).all()
    assert [u.role for u in flagged] == ["CUSTOMER"]


def test_one_customer_has_a_pending_quote_and_two_customers_own_services(app, seeded):
    with app.state.session_factory() as db:
        pending = db.scalars(select(Quote).where(Quote.status == "PENDING")).all()
        assert len(pending) == 1
        owner = db.get(ServiceRequest, pending[0].service_id)
        assert owner.status == "AWAITING_APPROVAL"
        owners = db.scalars(select(ServiceRequest.customer_id).distinct()).all()
    assert len(owners) >= 2


def test_history_distribution_gives_three_two_and_zero_record_categories(app, seeded):
    staff = User(id=0, role="TECHNICIAN")
    with app.state.session_factory() as db:
        three = analyze_similar_faults(db, staff, "EKRAN_KARTI_GOSTERIM").stats
        two = analyze_similar_faults(db, staff, "GUC_PSU").stats
        zero = analyze_similar_faults(db, staff, "SOGUTMA").stats
    assert three.sufficient and three.usable_count == 3
    assert (three.avg_cost_kurus, three.avg_days) == (150_000, 2)  # 1.500 TL, 2 gün
    assert not two.sufficient and two.usable_count == 2
    assert not zero.sufficient and zero.usable_count == 0


def test_history_has_blank_cost_duration_and_returned_records(app, seeded):
    with app.state.session_factory() as db:
        delivered = db.scalars(
            select(ServiceRequest).where(ServiceRequest.status == "DELIVERED")
        ).all()
        returned = count(app, ServiceRequest, ServiceRequest.status == "RETURNED_UNREPAIRED")
    assert any(r.final_amount_kurus is None for r in delivered)
    assert any(r.completed_at is None for r in delivered)
    assert returned >= 3


def test_history_is_identical_across_fresh_databases(tmp_path):
    """Sabit tohum: iki ayrı veritabanında aynı takip no ve ücretler."""
    from app.config import Config
    from app.db import Base, make_engine, make_write_session_factory

    snapshots = []
    for name in ("a", "b"):
        engine = make_engine(f"sqlite:///{tmp_path / (name + '.db')}")
        Base.metadata.create_all(engine)
        seed_database(make_write_session_factory(engine))
        with make_write_session_factory(engine)() as db:
            snapshots.append(
                db.execute(
                    select(
                        ServiceRequest.tracking_no,
                        ServiceRequest.fault_category,
                        ServiceRequest.final_amount_kurus,
                    ).order_by(ServiceRequest.tracking_no)
                ).all()
            )
    assert snapshots[0] == snapshots[1] and len(snapshots[0]) == 51
    assert Config  # import kullanımı


def test_failed_seed_leaves_nothing_behind(app):
    broken = deepcopy(load_catalog())
    broken["products"][5]["price_kurus"] = None  # NOT NULL ihlali, işlemin ortasında
    with pytest.raises(Exception):  # noqa: B017,PT011  (SQLAlchemy IntegrityError)
        seed_database(app.state.write_session_factory, broken)
    assert count(app, Product) == 0 and count(app, User) == 0 and count(app, DeviceModel) == 0


def test_cli_seed_prints_passwords_once_and_logs_nothing(tmp_path, monkeypatch, caplog):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'cli.db'}")
    caplog.set_level(logging.DEBUG)
    out = io.StringIO()
    assert cli_main(["seed"], out) == 0
    first = out.getvalue()
    assert "yonetici1@seed.test" in first and "BİR DAHA GÖSTERİLMEZ" in first
    passwords = [line.split()[-1] for line in first.splitlines() if "@seed.test" in line]
    assert len(passwords) == 20
    assert not any(p in caplog.text for p in passwords)
    assert not list(tmp_path.glob("*.txt")) and not list(tmp_path.glob("*.json"))
    second = io.StringIO()
    assert cli_main(["seed"], second) == 0
    assert "zaten" in second.getvalue() and not any(p in second.getvalue() for p in passwords)


def test_catalog_json_path_exists_and_is_valid():
    assert CATALOG_PATH.is_file()
    assert json.loads(CATALOG_PATH.read_text(encoding="utf-8"))["schema"] == "catalog/1"
