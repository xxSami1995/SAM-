from django.core.management import call_command
from django.test import TestCase
from rest_framework.test import APIClient

from erp import models as m
from erp.registry import RESOURCES
from erp.reports import REPORTS


class SmokeTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_demo", verbosity=0)

    def client_for(self, username):
        c = APIClient()
        r = c.post("/api/auth/login/", {"username": username, "password": "Sama@2026"}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        c.credentials(HTTP_AUTHORIZATION="Token " + r.data["token"])
        return c

    def test_admin_everything(self):
        c = self.client_for("admin")
        self.assertEqual(c.get("/api/schema/").status_code, 200)
        self.assertEqual(c.get("/api/dashboard/").status_code, 200)
        for name in RESOURCES:
            r = c.get(f"/api/r/{name}/?search=a")
            self.assertEqual(r.status_code, 200, (name, r.content[:300]))
            r = c.get(f"/api/r/{name}/")
            if r.data["results"]:
                rid = r.data["results"][0]["id"]
                self.assertEqual(c.get(f"/api/r/{name}/{rid}/").status_code, 200, name)
            self.assertEqual(c.get(f"/api/r/{name}/export/?fmt=xlsx").status_code, 200, name)
            self.assertEqual(c.get(f"/api/r/{name}/template/").status_code, 200, name)
        for key in REPORTS:
            r = c.get(f"/api/reports/{key}/")
            self.assertEqual(r.status_code, 200, (key, r.content[:300]))
        self.assertEqual(c.get("/api/search/?q=5W").status_code, 200)
        self.assertEqual(c.get("/api/backup/").status_code, 200)

    def test_salesman_van_sale_and_scope(self):
        c = self.client_for("rep_ruh1")
        u = m.User.objects.get(username="rep_ruh1")
        stock = c.get("/api/van/stock/").data
        self.assertTrue(stock["items"])
        cust = m.Customer.objects.filter(salesman=u).first()
        it = stock["items"][0]
        r = c.post("/api/van/sale/", {"customer": cust.id, "payment_type": "cash", "lines": [{"item": it["id"], "qty": 1}]}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        inv = c.get("/api/r/salesinvoices/").data
        self.assertTrue(all(row["salesman"] == u.id for row in inv["results"]))
        self.assertEqual(c.get("/api/r/journalentries/").status_code, 403)

    def test_quarantine_blocks_issue(self):
        c = self.client_for("admin")
        lot = m.Lot.objects.filter(status="quarantine").first()
        self.assertIsNotNone(lot)
        wh = m.Warehouse.objects.get(code="FAC-ADD")
        tr = c.post("/api/r/stocktransfers/", {"kind": "transfer", "from_warehouse": wh.id, "to_warehouse": m.Warehouse.objects.get(code="FAC-RAW").id,
                                               "lines": [{"item": lot.item_id, "qty": 10, "lot": lot.id}]}, format="json")
        self.assertEqual(tr.status_code, 201, tr.content)
        r = c.post(f"/api/r/stocktransfers/{tr.data['id']}/do/send/")
        self.assertEqual(r.status_code, 400)

    def test_production_flow_via_api(self):
        c = self.client_for("admin")
        bom = m.BOM.objects.filter(status="approved", product__code="FG-H37-4").first()
        r = c.post("/api/r/productionorders/", {"product": bom.product_id, "bom": bom.id, "qty_planned": 10}, format="json")
        oid = r.data["id"]
        for act in ["release", "blend"]:
            self.assertEqual(c.post(f"/api/r/productionorders/{oid}/do/{act}/").status_code, 200, act)
        qc = m.QCInspection.objects.get(production_order_id=oid, stage="blend")
        self.assertEqual(c.post(f"/api/r/qcinspections/{qc.id}/do/approve/").status_code, 200)
        self.assertEqual(c.post(f"/api/r/productionorders/{oid}/do/fill/", {"qty_produced": 10, "qty_rejected": 0}, format="json").status_code, 200)
        qc = m.QCInspection.objects.get(production_order_id=oid, stage="final")
        self.assertEqual(c.post(f"/api/r/qcinspections/{qc.id}/do/approve/").status_code, 200)
        o = m.ProductionOrder.objects.get(id=oid)
        self.assertEqual(o.status, "done")
        self.assertGreater(o.unit_cost, 0)
        self.assertEqual(c.get(f"/api/reports/lot_trace/?lot_no={o.batch_no}").status_code, 200)
