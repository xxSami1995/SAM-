"""Reports and dashboard. Each report returns {columns, rows, totals}."""
import datetime as dt
from decimal import Decimal

from django.db.models import Count, F, Q, Sum
from django.utils import timezone
from rest_framework.decorators import api_view
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from . import models as m, services as s
from .i18n import STATUSES

D0 = Decimal("0")


def C(key, ar, en, t="text"):
    return {"key": key, "label": [ar, en], "type": t}


def P(key, ar, en, t="date", ref=None, choices=None):
    return {"key": key, "label": [ar, en], "type": t, "ref": ref, "choices": choices}


def dates(p):
    today = timezone.localdate()
    d1 = p.get("date_from") or today.replace(day=1).isoformat()
    d2 = p.get("date_to") or today.isoformat()
    return d1, d2


def branch_filter(user, p, path="branch"):
    q = Q()
    if p.get("branch"):
        q &= Q(**{path: p["branch"]})
    if not (user.is_superuser or (user.role and user.role.all_branches)) and user.branch_id:
        q &= Q(**{path: user.branch_id})
    if user.role and user.role.code == "salesman" and path == "branch":
        q &= Q(salesman=user)
    return q


DATE_P = [P("date_from", "من تاريخ", "From"), P("date_to", "إلى تاريخ", "To")]
BRANCH_P = P("branch", "الفرع", "Branch", "fk", "branches")


# --------------------------------------------------------------------------- stock
def r_stock_balance(p, user):
    qs = m.StockMove.objects.all()
    if p.get("warehouse"):
        qs = qs.filter(warehouse_id=p["warehouse"])
    if p.get("kind"):
        qs = qs.filter(item__kind=p["kind"])
    if p.get("item"):
        qs = qs.filter(item_id=p["item"])
    if not (user.is_superuser or (user.role and user.role.all_branches)) and user.branch_id:
        qs = qs.filter(warehouse__branch_id=user.branch_id)
    group = ["warehouse__code", "warehouse__name", "item__code", "item__name", "item__avg_cost"]
    if p.get("by_lot"):
        group += ["lot__lot_no", "lot__status"]
    rows = qs.values(*group).annotate(qty=Sum("qty")).exclude(qty=0).order_by("warehouse__code", "item__code")
    out, tv = [], D0
    for r in rows:
        val = r["qty"] * r["item__avg_cost"]
        tv += val
        row = {"warehouse": f'{r["warehouse__code"]} {r["warehouse__name"]}', "item": f'{r["item__code"]} {r["item__name"]}',
               "qty": r["qty"], "cost": r["item__avg_cost"], "value": round(val, 2)}
        if p.get("by_lot"):
            row["lot"] = r["lot__lot_no"] or "-"
            row["lot_status"] = STATUSES.get(r["lot__status"], ("-",))[0] if r["lot__status"] else "-"
        out.append(row)
    cols = [C("warehouse", "المستودع", "Warehouse"), C("item", "الصنف", "Item")]
    if p.get("by_lot"):
        cols += [C("lot", "الدفعة", "Lot"), C("lot_status", "حالة الدفعة", "Lot status")]
    cols += [C("qty", "الكمية", "Qty", "num"), C("cost", "متوسط التكلفة", "Avg cost", "money"), C("value", "القيمة", "Value", "money")]
    return {"columns": cols, "rows": out, "totals": {"value": round(tv, 2)}}


def r_stock_ledger(p, user):
    d1, d2 = dates(p)
    qs = m.StockMove.objects.filter(date__date__gte=d1, date__date__lte=d2).select_related("item", "warehouse", "lot")
    if p.get("warehouse"):
        qs = qs.filter(warehouse_id=p["warehouse"])
    if p.get("item"):
        qs = qs.filter(item_id=p["item"])
    rows = [{"date": timezone.localtime(x.date).strftime("%Y-%m-%d %H:%M"), "ref": x.ref_no, "item": str(x.item), "warehouse": str(x.warehouse),
             "lot": x.lot.lot_no if x.lot else "", "in": x.qty if x.qty > 0 else "", "out": -x.qty if x.qty < 0 else "",
             "cost": x.unit_cost} for x in qs.order_by("date", "id")[:3000]]
    return {"columns": [C("date", "التاريخ", "Date"), C("ref", "المرجع", "Ref"), C("item", "الصنف", "Item"), C("warehouse", "المستودع", "Warehouse"),
                        C("lot", "الدفعة", "Lot"), C("in", "وارد", "In", "num"), C("out", "صادر", "Out", "num"), C("cost", "التكلفة", "Cost", "money")],
            "rows": rows}


def r_tank_ledger(p, user):
    tanks = m.Warehouse.objects.filter(kind__in=["tank", "blend"])
    if p.get("warehouse"):
        tanks = tanks.filter(id=p["warehouse"])
    rows = []
    for t in tanks:
        bal = m.StockMove.objects.filter(warehouse=t).aggregate(s=Sum("qty"))["s"] or D0
        ins = m.StockMove.objects.filter(warehouse=t, qty__gt=0).aggregate(s=Sum("qty"))["s"] or D0
        outs = -(m.StockMove.objects.filter(warehouse=t, qty__lt=0).aggregate(s=Sum("qty"))["s"] or D0)
        rows.append({"tank": str(t), "material": str(t.allowed_item or "-"), "capacity": t.capacity, "received": ins, "issued": outs,
                     "balance": bal, "fill": round(bal / t.capacity * 100, 1) if t.capacity else ""})
    return {"columns": [C("tank", "الخزان", "Tank"), C("material", "المادة", "Material"), C("capacity", "السعة", "Capacity", "num"),
                        C("received", "الوارد", "Received", "num"), C("issued", "المنصرف", "Issued", "num"),
                        C("balance", "الرصيد", "Balance", "num"), C("fill", "نسبة الامتلاء %", "Fill %", "num")], "rows": rows}


def r_lot_trace(p, user):
    lot = m.Lot.objects.filter(Q(lot_no=p.get("lot_no", "").strip()) | Q(id=p.get("lot") or 0)).first()
    if not lot:
        return {"columns": [C("info", "معلومة", "Info")], "rows": [{"info": "أدخل رقم الدفعة / enter a lot number"}]}
    rows = [{"level": "الدفعة / Lot", "doc": lot.lot_no, "item": str(lot.item), "lot": lot.supplier_lot or "", "qty": "",
             "info": STATUSES.get(lot.status, (lot.status,))[0]}]
    if lot.production_order_id:
        po = lot.production_order
        rows.append({"level": "أمر الإنتاج / Production", "doc": po.no, "item": str(po.product), "lot": po.batch_no, "qty": po.qty_produced,
                     "info": f"cost {po.unit_cost:.4f}"})
        for c in po.consumptions.select_related("item", "lot", "warehouse"):
            rows.append({"level": f"مكون ({c.stage}) / Input", "doc": str(c.warehouse), "item": str(c.item), "lot": c.lot.lot_no if c.lot else "",
                         "qty": c.qty, "info": f"supplier lot {c.lot.supplier_lot}" if c.lot and c.lot.supplier_lot else ""})
    for mv in m.StockMove.objects.filter(lot=lot).select_related("warehouse").order_by("date"):
        rows.append({"level": "حركة / Movement", "doc": mv.ref_no, "item": str(mv.warehouse), "lot": "", "qty": mv.qty,
                     "info": timezone.localtime(mv.date).strftime("%Y-%m-%d")})
    for c in m.ProductionConsumption.objects.filter(lot=lot).select_related("order"):
        rows.append({"level": "استخدم في / Used in", "doc": c.order.no, "item": str(c.order.product), "lot": c.order.batch_no, "qty": c.qty, "info": ""})
    return {"columns": [C("level", "المستوى", "Level"), C("doc", "المستند", "Document"), C("item", "الصنف/الموقع", "Item/location"),
                        C("lot", "دفعة", "Lot"), C("qty", "الكمية", "Qty", "num"), C("info", "معلومات", "Info")], "rows": rows}


def r_low_stock(p, user):
    rows = []
    for it in m.Item.objects.filter(active=True, reorder_level__gt=0):
        b = s.balance(it, approved_only=True)
        if b <= it.reorder_level:
            rows.append({"item": str(it), "kind": it.get_kind_display(), "balance": b, "reorder": it.reorder_level})
    return {"columns": [C("item", "الصنف", "Item"), C("kind", "النوع", "Kind"), C("balance", "الرصيد", "Balance", "num"),
                        C("reorder", "حد الطلب", "Reorder level", "num")], "rows": rows}


def r_van_stock(p, user):
    vans = m.Warehouse.objects.filter(kind="van")
    if not (user.is_superuser or (user.role and user.role.all_branches)) and user.branch_id:
        vans = vans.filter(branch_id=user.branch_id)
    if user.role and user.role.code == "salesman":
        vans = vans.filter(id=user.van_id)
    rows = []
    for v in vans:
        for r in m.StockMove.objects.filter(warehouse=v).values("item__code", "item__name", "item__sale_price").annotate(q=Sum("qty")).filter(q__gt=0):
            rows.append({"van": str(v), "salesman": str(v.salesman or ""), "item": f'{r["item__code"]} {r["item__name"]}', "qty": r["q"],
                         "value": round(r["q"] * r["item__sale_price"], 2)})
    return {"columns": [C("van", "السيارة", "Van"), C("salesman", "المندوب", "Salesman"), C("item", "الصنف", "Item"),
                        C("qty", "الكمية", "Qty", "num"), C("value", "القيمة بسعر البيع", "Value @ price", "money")], "rows": rows,
            "totals": {"value": sum(r["value"] for r in rows)}}


# --------------------------------------------------------------------------- sales
def r_sales(p, user):
    d1, d2 = dates(p)
    by = p.get("group_by") or "branch"
    path = {"branch": "doc__branch__name", "salesman": "doc__salesman__full_name", "item": "item__name",
            "customer": "doc__customer__name", "family": "item__family", "day": "doc__date"}[by]
    qs = m.SalesInvoiceLine.objects.filter(doc__status="posted", doc__date__gte=d1, doc__date__lte=d2)
    qs = qs.filter(branch_filter(user, p, "doc__branch")) if True else qs
    if user.role and user.role.code == "salesman":
        qs = qs.filter(doc__salesman=user)
    rows = []
    agg = {}
    for ln in qs.values(path, "qty", "unit_price", "discount_pct", "unit_cost", "item__pack_size_l"):
        k = ln[path] or "-"
        a = agg.setdefault(k, {"qty": D0, "liters": D0, "net": D0, "cost": D0})
        net = ln["qty"] * ln["unit_price"] * (1 - ln["discount_pct"] / 100)
        a["qty"] += ln["qty"]
        a["liters"] += ln["qty"] * (ln["item__pack_size_l"] or 0)
        a["net"] += net
        a["cost"] += ln["qty"] * ln["unit_cost"]
    for k, a in sorted(agg.items(), key=lambda x: -x[1]["net"]):
        profit = a["net"] - a["cost"]
        label = dict(m.FAMILIES).get(k, k) if by == "family" else str(k)
        rows.append({"key": label, "qty": a["qty"], "liters": round(a["liters"], 1), "net": round(a["net"], 2), "cost": round(a["cost"], 2),
                     "profit": round(profit, 2), "margin": round(profit / a["net"] * 100, 1) if a["net"] else 0})
    tot = {k: round(sum(r[k] for r in rows), 2) for k in ("qty", "liters", "net", "cost", "profit")}
    return {"columns": [C("key", "البند", "Group"), C("qty", "الكمية", "Qty", "num"), C("liters", "لترات", "Liters", "num"),
                        C("net", "صافي المبيعات", "Net sales", "money"), C("cost", "التكلفة", "Cost", "money"),
                        C("profit", "الربح", "Profit", "money"), C("margin", "هامش %", "Margin %", "num")], "rows": rows, "totals": tot}


def r_salesman_perf(p, user):
    d1, d2 = dates(p)
    d1d = dt.date.fromisoformat(d1)
    users = m.User.objects.filter(role__code="salesman")
    if not (user.is_superuser or (user.role and user.role.all_branches)) and user.branch_id:
        users = users.filter(branch_id=user.branch_id)
    if user.role and user.role.code == "salesman":
        users = users.filter(id=user.id)
    rows = []
    for u in users:
        inv = m.SalesInvoice.objects.filter(salesman=u, status="posted", date__gte=d1, date__lte=d2)
        a = inv.aggregate(net=Sum(F("subtotal") - F("discount")), cost=Sum("cost_total"), n=Count("id"))
        net = a["net"] or D0
        coll = m.CustomerReceipt.objects.filter(salesman=u, status="posted", date__gte=d1, date__lte=d2).aggregate(s=Sum("amount"))["s"] or D0
        tgt = m.SalesTarget.objects.filter(salesman=u, year=d1d.year, month=d1d.month).first()
        t = tgt.target_amount if tgt else D0
        rows.append({"salesman": str(u), "branch": str(u.branch or ""), "invoices": a["n"], "net": round(net, 2),
                     "profit": round(net - (a["cost"] or D0), 2), "collected": coll, "target": t,
                     "achieved": round(net / t * 100, 1) if t else "", "commission": round(net * u.commission_pct / 100, 2),
                     "custody": s.salesman_custody(u)})
    return {"columns": [C("salesman", "المندوب", "Salesman"), C("branch", "الفرع", "Branch"), C("invoices", "عدد الفواتير", "Invoices", "num"),
                        C("net", "صافي المبيعات", "Net sales", "money"), C("profit", "الربح", "Profit", "money"),
                        C("collected", "التحصيل", "Collected", "money"), C("target", "المستهدف", "Target", "money"),
                        C("achieved", "نسبة التحقيق %", "Achieved %", "num"), C("commission", "العمولة", "Commission", "money"),
                        C("custody", "عهدة نقدية", "Cash custody", "money")], "rows": rows}


def aging(rows_src, partner_field, account_code, sign):
    today = timezone.localdate()
    agg = {}
    for ln in m.JournalLine.objects.filter(account__code=account_code).exclude(**{partner_field: None}).values(
            partner_field, partner_field + "__name", "doc__date", "debit", "credit"):
        k = (ln[partner_field], ln[partner_field + "__name"])
        a = agg.setdefault(k, {"b0": D0, "b30": D0, "b60": D0, "b90": D0})
        amt = (ln["debit"] - ln["credit"]) * sign
        days = (today - ln["doc__date"]).days
        b = "b0" if days <= 30 else "b30" if days <= 60 else "b60" if days <= 90 else "b90"
        a[b] += amt
    rows = []
    for (pid, name), a in agg.items():
        total = sum(a.values())
        if abs(total) < Decimal("0.01"):
            continue
        rows.append({"partner": name, **{k: round(v, 2) for k, v in a.items()}, "total": round(total, 2)})
    rows.sort(key=lambda r: -r["total"])
    cols = [C("partner", "الاسم", "Name"), C("b0", "0-30 يوم", "0-30", "money"), C("b30", "31-60", "31-60", "money"),
            C("b60", "61-90", "61-90", "money"), C("b90", "أكثر من 90", "90+", "money"), C("total", "الإجمالي", "Total", "money")]
    return {"columns": cols, "rows": rows, "totals": {k: round(sum(r[k] for r in rows), 2) for k in ("b0", "b30", "b60", "b90", "total")}}


def r_ar_aging(p, user):
    return aging(None, "customer", s.ACC["ar"], 1)


def r_ap_aging(p, user):
    return aging(None, "supplier", s.ACC["ap"], -1)


def r_statement(p, user):
    d1, d2 = dates(p)
    if p.get("customer"):
        flt, code, sign = {"customer_id": p["customer"]}, s.ACC["ar"], 1
    elif p.get("supplier"):
        flt, code, sign = {"supplier_id": p["supplier"]}, s.ACC["ap"], -1
    else:
        return {"columns": [C("info", "معلومة", "Info")], "rows": [{"info": "اختر عميلاً أو مورداً / choose a customer or supplier"}]}
    base = m.JournalLine.objects.filter(account__code=code, **flt)
    o = base.filter(doc__date__lt=d1).aggregate(d=Sum("debit"), c=Sum("credit"))
    bal = ((o["d"] or D0) - (o["c"] or D0)) * sign
    rows = [{"date": d1, "doc": "", "memo": "رصيد افتتاحي / Opening", "debit": "", "credit": "", "balance": bal}]
    for ln in base.filter(doc__date__gte=d1, doc__date__lte=d2).select_related("doc").order_by("doc__date", "id"):
        bal += (ln.debit - ln.credit) * sign
        rows.append({"date": ln.doc.date.isoformat(), "doc": ln.doc.ref_no or ln.doc.no, "memo": ln.doc.memo, "debit": ln.debit or "",
                     "credit": ln.credit or "", "balance": bal})
    return {"columns": [C("date", "التاريخ", "Date"), C("doc", "المستند", "Doc"), C("memo", "البيان", "Memo"), C("debit", "مدين", "Debit", "money"),
                        C("credit", "دائن", "Credit", "money"), C("balance", "الرصيد", "Balance", "money")], "rows": rows}


# ---------------------------------------------------------------------- accounting
def _tb(p, user, d1=None, d2=None):
    qs = m.JournalLine.objects.filter(doc__status="posted")
    if d1:
        qs = qs.filter(doc__date__gte=d1)
    if d2:
        qs = qs.filter(doc__date__lte=d2)
    if p.get("branch"):
        qs = qs.filter(branch_id=p["branch"])
    return qs.values("account__code", "account__name", "account__type").annotate(d=Sum("debit"), c=Sum("credit")).order_by("account__code")


def r_trial_balance(p, user):
    d1, d2 = dates(p)
    rows = [{"code": r["account__code"], "account": r["account__name"], "debit": r["d"], "credit": r["c"],
             "balance": r["d"] - r["c"]} for r in _tb(p, user, None, d2)]
    return {"columns": [C("code", "الرمز", "Code"), C("account", "الحساب", "Account"), C("debit", "مدين", "Debit", "money"),
                        C("credit", "دائن", "Credit", "money"), C("balance", "الرصيد", "Balance", "money")], "rows": rows,
            "totals": {"debit": sum(r["debit"] for r in rows), "credit": sum(r["credit"] for r in rows)}}


def r_income(p, user):
    d1, d2 = dates(p)
    rows, inc, exp = [], D0, D0
    for r in _tb(p, user, d1, d2):
        if r["account__type"] == "income":
            v = r["c"] - r["d"]
            inc += v
        elif r["account__type"] == "expense":
            v = r["d"] - r["c"]
            exp += v
        else:
            continue
        rows.append({"code": r["account__code"], "account": r["account__name"], "type": dict(m.ACC_TYPES)[r["account__type"]], "amount": v})
    rows.append({"code": "", "account": "صافي الربح / Net profit", "type": "", "amount": inc - exp})
    return {"columns": [C("code", "الرمز", "Code"), C("account", "الحساب", "Account"), C("type", "النوع", "Type"),
                        C("amount", "المبلغ", "Amount", "money")], "rows": rows}


def r_balance_sheet(p, user):
    d1, d2 = dates(p)
    rows, net = [], D0
    for r in _tb(p, user, None, d2):
        t = r["account__type"]
        v = r["d"] - r["c"]
        if t in ("income", "expense"):
            net -= v
            continue
        rows.append({"code": r["account__code"], "account": r["account__name"], "type": dict(m.ACC_TYPES)[t],
                     "amount": v if t == "asset" else -v})
    rows.append({"code": "", "account": "أرباح الفترة / Current profit", "type": "حقوق ملكية", "amount": net})
    return {"columns": [C("code", "الرمز", "Code"), C("account", "الحساب", "Account"), C("type", "النوع", "Type"),
                        C("amount", "المبلغ", "Amount", "money")], "rows": rows}


def r_vat(p, user):
    d1, d2 = dates(p)
    out = m.SalesInvoice.objects.filter(status="posted", date__gte=d1, date__lte=d2).aggregate(b=Sum(F("subtotal") - F("discount")), v=Sum("vat"))
    ret = m.SalesReturn.objects.filter(status="posted", date__gte=d1, date__lte=d2).aggregate(b=Sum("subtotal"), v=Sum("vat"))
    inp = m.GoodsReceipt.objects.filter(status="posted", date__gte=d1, date__lte=d2).aggregate(b=Sum("subtotal"), v=Sum("vat"))
    exp = m.Expense.objects.filter(status="posted", date__gte=d1, date__lte=d2).aggregate(b=Sum("amount"), v=Sum("vat"))
    z = lambda x: x or D0  # noqa
    rows = [
        {"line": "المبيعات الخاضعة للضريبة / Standard rated sales", "base": z(out["b"]), "vat": z(out["v"])},
        {"line": "مرتجعات المبيعات / Sales returns", "base": -z(ret["b"]), "vat": -z(ret["v"])},
        {"line": "المشتريات الخاضعة للضريبة / Standard rated purchases", "base": z(inp["b"]), "vat": z(inp["v"])},
        {"line": "المصروفات / Expenses", "base": z(exp["b"]), "vat": z(exp["v"])},
    ]
    net = z(out["v"]) - z(ret["v"]) - z(inp["v"]) - z(exp["v"])
    rows.append({"line": "صافي الضريبة المستحقة / Net VAT due", "base": "", "vat": net})
    return {"columns": [C("line", "البند", "Line"), C("base", "المبلغ", "Amount", "money"), C("vat", "الضريبة", "VAT", "money")], "rows": rows}


def r_branch_pl(p, user):
    d1, d2 = dates(p)
    rows = []
    for b in m.Branch.objects.all():
        qs = m.JournalLine.objects.filter(doc__status="posted", doc__date__gte=d1, doc__date__lte=d2, branch=b)
        inc = qs.filter(account__type="income").aggregate(d=Sum("debit"), c=Sum("credit"))
        exp = qs.filter(account__type="expense").aggregate(d=Sum("debit"), c=Sum("credit"))
        i = (inc["c"] or D0) - (inc["d"] or D0)
        e = (exp["d"] or D0) - (exp["c"] or D0)
        rows.append({"branch": b.name, "income": i, "expense": e, "profit": i - e})
    return {"columns": [C("branch", "الفرع", "Branch"), C("income", "الإيرادات", "Income", "money"), C("expense", "المصروفات", "Expenses", "money"),
                        C("profit", "الربح", "Profit", "money")], "rows": rows}


# ---------------------------------------------------------------------- production
def r_production_cost(p, user):
    d1, d2 = dates(p)
    rows = []
    for o in m.ProductionOrder.objects.filter(date__gte=d1, date__lte=d2).select_related("product"):
        std = o.product.std_cost * o.qty_produced
        rows.append({"no": o.no, "batch": o.batch_no, "product": str(o.product), "status": STATUSES.get(o.status, (o.status,))[0],
                     "planned": o.qty_planned, "produced": o.qty_produced, "rejected": o.qty_rejected, "material": o.material_cost,
                     "packaging": o.packaging_cost, "conversion": o.conversion_cost, "total": o.total_cost, "unit": round(o.unit_cost, 4),
                     "variance": round(o.total_cost - std, 2) if o.status == "done" else ""})
    return {"columns": [C("no", "الأمر", "Order"), C("batch", "التشغيلة", "Batch"), C("product", "المنتج", "Product"), C("status", "الحالة", "Status"),
                        C("planned", "مخطط", "Planned", "num"), C("produced", "منتج", "Produced", "num"), C("rejected", "مرفوض", "Rejected", "num"),
                        C("material", "مواد", "Materials", "money"), C("packaging", "تعبئة", "Packaging", "money"),
                        C("conversion", "تشغيل", "Conversion", "money"), C("total", "الإجمالي", "Total", "money"),
                        C("unit", "تكلفة الوحدة", "Unit cost", "money"), C("variance", "انحراف عن المعياري", "Variance vs std", "money")], "rows": rows}


def r_qc_summary(p, user):
    d1, d2 = dates(p)
    rows = []
    for st, lab in m.QC_STAGES:
        qs = m.QCInspection.objects.filter(stage=st, date__gte=d1, date__lte=d2)
        rows.append({"stage": lab, **{r: qs.filter(result=r).count() for r, _ in m.QC_RESULTS}})
    return {"columns": [C("stage", "المرحلة", "Stage")] + [C(r, l, r.title(), "num") for r, l in m.QC_RESULTS], "rows": rows}


REPORTS = {
    "stock_balance": {"label": ["أرصدة المخزون", "Stock balance"], "module": "inventory", "fn": r_stock_balance,
                      "params": [P("warehouse", "المستودع", "Warehouse", "fk", "warehouses"), P("item", "الصنف", "Item", "fk", "items"),
                                 P("kind", "نوع الصنف", "Item kind", "choice", choices=m.ITEM_KINDS), P("by_lot", "حسب الدفعة", "By lot", "bool")]},
    "stock_ledger": {"label": ["كرت الصنف / حركة المخزون", "Stock ledger"], "module": "inventory", "fn": r_stock_ledger,
                     "params": DATE_P + [P("warehouse", "المستودع", "Warehouse", "fk", "warehouses"), P("item", "الصنف", "Item", "fk", "items")]},
    "tank_ledger": {"label": ["أرصدة الخزانات", "Tank ledger"], "module": "inventory", "fn": r_tank_ledger,
                    "params": [P("warehouse", "الخزان", "Tank", "fk", "warehouses")]},
    "van_stock": {"label": ["مخزون سيارات المندوبين", "Van stock"], "module": "inventory", "fn": r_van_stock, "params": []},
    "low_stock": {"label": ["أصناف تحت حد الطلب", "Low stock"], "module": "inventory", "fn": r_low_stock, "params": []},
    "lot_trace": {"label": ["تتبع الدفعة (Traceability)", "Lot traceability"], "module": "production", "fn": r_lot_trace,
                  "params": [P("lot_no", "رقم الدفعة/التشغيلة", "Lot / batch no", "text")]},
    "production_cost": {"label": ["تكلفة الإنتاج والانحرافات", "Production cost & variance"], "module": "production", "fn": r_production_cost, "params": DATE_P},
    "qc_summary": {"label": ["ملخص فحوصات الجودة", "QC summary"], "module": "quality", "fn": r_qc_summary, "params": DATE_P},
    "sales": {"label": ["تحليل المبيعات والربحية", "Sales & profitability"], "module": "sales", "fn": r_sales,
              "params": DATE_P + [BRANCH_P, P("group_by", "تجميع حسب", "Group by", "choice", choices=[
                  ("branch", "الفرع"), ("salesman", "المندوب"), ("item", "المنتج"), ("customer", "العميل"), ("family", "عائلة المنتج"), ("day", "اليوم")])]},
    "salesman_perf": {"label": ["أداء المندوبين والعمولات", "Salesman performance"], "module": "sales", "fn": r_salesman_perf, "params": DATE_P},
    "ar_aging": {"label": ["أعمار ديون العملاء", "AR aging"], "module": "sales", "fn": r_ar_aging, "params": []},
    "ap_aging": {"label": ["أعمار أرصدة الموردين", "AP aging"], "module": "purchasing", "fn": r_ap_aging, "params": []},
    "statement": {"label": ["كشف حساب عميل/مورد", "Partner statement"], "module": "accounting", "fn": r_statement,
                  "params": DATE_P + [P("customer", "العميل", "Customer", "fk", "customers"), P("supplier", "المورد", "Supplier", "fk", "suppliers")]},
    "trial_balance": {"label": ["ميزان المراجعة", "Trial balance"], "module": "accounting", "fn": r_trial_balance, "params": DATE_P + [BRANCH_P]},
    "income": {"label": ["قائمة الدخل", "Income statement"], "module": "accounting", "fn": r_income, "params": DATE_P + [BRANCH_P]},
    "balance_sheet": {"label": ["الميزانية العمومية", "Balance sheet"], "module": "accounting", "fn": r_balance_sheet, "params": DATE_P},
    "branch_pl": {"label": ["ربحية الفروع", "Branch profitability"], "module": "accounting", "fn": r_branch_pl, "params": DATE_P},
    "vat": {"label": ["إقرار ضريبة القيمة المضافة", "VAT return"], "module": "accounting", "fn": r_vat, "params": DATE_P},
}


@api_view(["GET"])
def report_meta(request):
    return Response({k: {"label": v["label"], "params": v["params"]} for k, v in REPORTS.items()})


@api_view(["GET"])
def run_report(request, key):
    rep = REPORTS[key]
    u = request.user
    if not (u.can(rep["module"], "view") or u.can("reports", "view")):
        raise PermissionDenied()
    data = rep["fn"](request.query_params, u)
    if request.query_params.get("fmt") in ("xlsx", "csv"):
        from .api import table_response
        lang = 0 if request.query_params.get("lang", "ar") == "ar" else 1
        head = [c["label"][lang] for c in data["columns"]]
        rows = [[float(r.get(c["key"])) if isinstance(r.get(c["key"]), Decimal) else r.get(c["key"]) for c in data["columns"]] for r in data["rows"]]
        return table_response(key, head, rows, request.query_params["fmt"])
    return Response(data)


@api_view(["GET"])
def dashboard(request):
    u = request.user
    today = timezone.localdate()
    m1 = today.replace(day=1)
    inv = m.SalesInvoice.objects.filter(status="posted")
    if not (u.is_superuser or (u.role and u.role.all_branches)) and u.branch_id:
        inv = inv.filter(branch_id=u.branch_id)
    if u.role and u.role.code == "salesman":
        inv = inv.filter(salesman=u)
    net = F("subtotal") - F("discount")
    sales_today = inv.filter(date=today).aggregate(s=Sum(net))["s"] or D0
    sales_month = inv.filter(date__gte=m1).aggregate(s=Sum(net))["s"] or D0
    profit_month = sales_month - (inv.filter(date__gte=m1).aggregate(s=Sum("cost_total"))["s"] or D0)
    days = []
    for i in range(13, -1, -1):
        d = today - dt.timedelta(days=i)
        days.append({"label": d.strftime("%m-%d"), "value": inv.filter(date=d).aggregate(s=Sum(net))["s"] or 0})
    by_branch = [{"label": r["branch__name"] or "-", "value": r["s"]} for r in
                 inv.filter(date__gte=m1).values("branch__name").annotate(s=Sum(net)).order_by("-s")]
    top = [{"label": r["item__name"], "value": r["s"]} for r in
           m.SalesInvoiceLine.objects.filter(doc__in=inv.filter(date__gte=m1)).values("item__name")
           .annotate(s=Sum(F("qty") * F("unit_price"))).order_by("-s")[:6]]
    stock_value = sum((r["q"] or 0) * r["item__avg_cost"] for r in
                      m.StockMove.objects.values("item", "item__avg_cost").annotate(q=Sum("qty")))
    ar = m.JournalLine.objects.filter(account__code=s.ACC["ar"]).aggregate(d=Sum("debit"), c=Sum("credit"))
    ap = m.JournalLine.objects.filter(account__code=s.ACC["ap"]).aggregate(d=Sum("debit"), c=Sum("credit"))
    prod = {st: m.ProductionOrder.objects.filter(status=st).count() for st in ["released", "blend_qc", "blend_approved", "final_qc"]}
    pending = {
        "qc": m.QCInspection.objects.filter(result="pending").count(),
        "po": m.PurchaseOrder.objects.filter(status="draft").count(),
        "pr": m.PurchaseRequisition.objects.filter(status="submitted").count(),
        "transfers": m.StockTransfer.objects.filter(status="sent").count(),
        "leaves": m.LeaveRequest.objects.filter(status="draft").count(),
    }
    tanks = [{"label": t.code, "name": t.name, "capacity": t.capacity,
              "value": m.StockMove.objects.filter(warehouse=t).aggregate(s=Sum("qty"))["s"] or 0}
             for t in m.Warehouse.objects.filter(kind="tank").order_by("code")]
    recent = [{"id": i.id, "no": i.no, "customer": i.customer.name, "total": i.total, "date": i.date}
              for i in inv.select_related("customer").order_by("-id")[:8]]
    return Response({
        "kpis": {"sales_today": sales_today, "sales_month": sales_month, "profit_month": profit_month,
                 "stock_value": round(stock_value, 2), "ar": (ar["d"] or 0) - (ar["c"] or 0), "ap": (ap["c"] or 0) - (ap["d"] or 0),
                 "custody": s.salesman_custody(u) if u.role and u.role.code == "salesman" else None},
        "sales_days": days, "by_branch": by_branch, "top_items": top, "production": prod, "pending": pending,
        "tanks": tanks, "recent": recent,
    })
