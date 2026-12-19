"""Business logic: stock ledger, accounting postings and document workflows."""
import base64
import hashlib
import uuid
from decimal import Decimal

from django.db import transaction
from django.db.models import Sum
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from . import models as m

D0 = Decimal("0")


def err(ar, en):
    raise ValidationError({"detail": f"{ar} / {en}"})


def q(v):
    return Decimal(str(v or 0))


# ------------------------------------------------------------------------ accounts
ACC = {
    "cash": "1101", "bank": "1102", "custody": "1103", "ar": "1201",
    "inv_raw": "1301", "inv_pack": "1302", "inv_fg": "1303", "vat_in": "1401",
    "fixed": "1501", "acc_dep": "1509", "ap": "2101", "vat_out": "2201",
    "salaries_payable": "2301", "gosi_payable": "2302", "capital": "3101",
    "sales": "4101", "sales_returns": "4102", "cogs": "5101", "variance": "5201",
    "conversion_applied": "5202", "salaries": "5301", "depreciation": "5302",
    "adjustments": "5307",
}


def acc(key):
    return m.Account.objects.get(code=ACC.get(key, key))


def inv_account(item):
    if item.kind in ("base_oil", "additive"):
        return "inv_raw"
    if item.kind == "finished":
        return "inv_fg"
    return "inv_pack"


def method_account(method, salesman=None):
    if method == "cash":
        return "custody" if salesman else "cash"
    return "bank"


def post_journal(date, memo, source, ref_no, lines, branch=None):
    """lines: list of (account_key, debit, credit, extra dict)."""
    lines = [l for l in lines if round(q(l[1]), 2) or round(q(l[2]), 2)]
    if not lines:
        return None
    dr = sum(round(q(l[1]), 2) for l in lines)
    cr = sum(round(q(l[2]), 2) for l in lines)
    diff = dr - cr
    if diff:  # rounding difference goes to the last line
        k, d, c, x = lines[-1]
        lines[-1] = (k, d, q(c) + diff, x) if c else (k, q(d) - diff, c, x)
    je = m.JournalEntry.objects.create(date=date, memo=memo, source=source, ref_no=ref_no,
                                       branch=branch, status="posted", total=dr)
    for key, d, c, extra in lines:
        m.JournalLine.objects.create(doc=je, account=acc(key), debit=round(q(d), 2), credit=round(q(c), 2),
                                     branch=extra.get("branch", branch), customer=extra.get("customer"),
                                     supplier=extra.get("supplier"), salesman=extra.get("salesman"),
                                     note=extra.get("note", ""))
    return je


# --------------------------------------------------------------------------- stock
def lot_balances(item, warehouse, approved_only=True):
    qs = m.StockMove.objects.filter(item=item, warehouse=warehouse)
    rows = qs.values("lot").annotate(q=Sum("qty")).filter(q__gt=0).order_by("lot")
    lots = {l.id: l for l in m.Lot.objects.filter(id__in=[r["lot"] for r in rows if r["lot"]])}
    out = []
    for r in rows:
        lot = lots.get(r["lot"]) if r["lot"] else None
        if approved_only and lot and lot.status != "approved":
            continue
        out.append((lot, r["q"]))
    return out


def balance(item, warehouse=None, approved_only=False):
    qs = m.StockMove.objects.filter(item=item)
    if warehouse:
        qs = qs.filter(warehouse=warehouse)
    if approved_only:
        from django.db.models import Q
        qs = qs.filter(Q(lot__isnull=True) | Q(lot__status="approved"))
    return qs.aggregate(s=Sum("qty"))["s"] or D0


def _move(item, wh, qty, lot, cost, ref, note=""):
    from .middleware import get_current_user
    u = get_current_user()
    return m.StockMove.objects.create(
        item=item, warehouse=wh, qty=qty, lot=lot, unit_cost=cost, ref_type=ref[0], ref_id=ref[1],
        ref_no=ref[2], note=note, user=u if getattr(u, "is_authenticated", False) else None)


def receive(item, wh, qty, lot, cost, ref, note=""):
    qty = q(qty)
    if qty <= 0:
        return
    if wh.kind == "tank":
        if wh.allowed_item_id and wh.allowed_item_id != item.id:
            err(f"الخزان {wh.code} مخصص لمادة أخرى", f"Tank {wh.code} is reserved for another material")
        if wh.capacity and balance(item, wh) + qty > wh.capacity:
            err(f"تجاوز سعة الخزان {wh.code}", f"Tank {wh.code} capacity exceeded")
    return _move(item, wh, qty, lot, cost, ref, note)


def issue(item, wh, qty, ref, lot=None, note=""):
    """Issue qty using FIFO over approved lots. Returns list of (lot, qty, unit_cost)."""
    qty = q(qty)
    if qty <= 0:
        return []
    if lot is not None:
        if lot.status != "approved":
            err(f"الدفعة {lot.lot_no} غير معتمدة من الجودة", f"Lot {lot.lot_no} is not QC approved")
        avail = [(l, b) for l, b in lot_balances(item, wh) if l and l.id == lot.id]
    else:
        avail = lot_balances(item, wh)
    total = sum(b for _, b in avail)
    if total < qty:
        err(f"الكمية غير متوفرة للصنف {item.name} في {wh.name}: المتاح {total:.2f} المطلوب {qty:.2f}",
            f"Insufficient approved stock for {item.code} in {wh.code}: available {total:.2f}, needed {qty:.2f}")
    out, left = [], qty
    for l, b in avail:
        take = min(b, left)
        cost = l.unit_cost if l and l.unit_cost else item.avg_cost
        _move(item, wh, -take, l, cost, ref, note)
        out.append((l, take, cost))
        left -= take
        if left <= 0:
            break
    return out


def update_avg_cost(item, qty, cost):
    on_hand = balance(item)  # already includes new qty
    prev = on_hand - q(qty)
    if on_hand > 0:
        item.avg_cost = ((max(prev, D0) * item.avg_cost) + q(qty) * q(cost)) / on_hand
    else:
        item.avg_cost = q(cost)
    item.save(update_fields=["avg_cost"])


def new_lot(item, prefix="L", **kw):
    lot_no = m.Sequence.take(f"{prefix}{timezone.localdate():%y%m}")
    return m.Lot.objects.create(item=item, lot_no=lot_no, **kw)


def _set_status(doc, status, user=None, approve=False):
    doc.status = status
    fields = ["status"]
    if approve:
        doc.approved_by = user if getattr(user, "is_authenticated", False) else None
        doc.approved_at = timezone.now()
        fields += ["approved_by", "approved_at"]
    doc.save(update_fields=fields)
    return doc


def need(doc, *statuses):
    if doc.status not in statuses:
        err(f"لا يمكن تنفيذ الإجراء في الحالة الحالية ({doc.status})", f"Action not allowed in status '{doc.status}'")


# ------------------------------------------------------------------------ purchasing
def pr_submit(doc, user, data):
    need(doc, "draft")
    return _set_status(doc, "submitted", user)


def pr_approve(doc, user, data):
    need(doc, "submitted", "draft")
    return _set_status(doc, "approved", user, True)


def pr_reject(doc, user, data):
    need(doc, "submitted", "draft")
    return _set_status(doc, "rejected", user)


def pr_to_po(doc, user, data):
    need(doc, "approved")
    supplier = m.Supplier.objects.filter(id=data.get("supplier")).first() or m.Supplier.objects.filter(approved=True).first()
    if not supplier:
        err("لا يوجد مورد", "No supplier")
    po = m.PurchaseOrder.objects.create(supplier=supplier, requisition=doc, expected_date=doc.required_date)
    for ln in doc.lines.all():
        m.PurchaseOrderLine.objects.create(doc=po, item=ln.item, qty=ln.qty, unit_price=ln.item.std_cost, vat_rate=ln.item.vat_rate)
    po.recalc()
    _set_status(doc, "ordered", user)
    return po


def po_approve(doc, user, data):
    need(doc, "draft")
    if not doc.lines.exists():
        err("أمر الشراء بدون أصناف", "Purchase order has no lines")
    return _set_status(doc, "approved", user, True)


def po_cancel(doc, user, data):
    need(doc, "draft", "approved")
    return _set_status(doc, "cancelled", user)


def po_to_grn(doc, user, data):
    need(doc, "approved", "partial")
    wh = m.Warehouse.objects.filter(kind="raw").first()
    grn = m.GoodsReceipt.objects.create(supplier=doc.supplier, purchase_order=doc, warehouse=wh)
    for ln in doc.lines.all():
        rest = ln.qty - ln.received_qty
        if rest > 0:
            m.GoodsReceiptLine.objects.create(doc=grn, item=ln.item, qty=rest, unit_price=ln.unit_price, vat_rate=ln.vat_rate)
    grn.recalc()
    return grn


@transaction.atomic
def grn_post(doc, user, data):
    need(doc, "draft")
    lines = list(doc.lines.select_related("item", "warehouse"))
    if not lines:
        err("لا توجد أصناف", "No lines")
    ref = ("goodsreceipts", doc.id, doc.no)
    inv_totals = {}
    for ln in lines:
        wh = ln.warehouse or doc.warehouse
        status = "quarantine" if ln.item.requires_qc else "approved"
        lot = new_lot(ln.item, "R", supplier_lot=ln.supplier_lot, supplier=doc.supplier, status=status,
                      expiry_date=ln.expiry_date, unit_cost=ln.unit_price)
        ln.lot = lot
        ln.save(update_fields=["lot"])
        receive(ln.item, wh, ln.qty, lot, ln.unit_price, ref)
        update_avg_cost(ln.item, ln.qty, ln.unit_price)
        if status == "quarantine":
            m.QCInspection.objects.create(stage="incoming", lot=lot, note=f"{doc.no} - {ln.item.name}")
        k = inv_account(ln.item)
        inv_totals[k] = inv_totals.get(k, D0) + ln.qty * ln.unit_price
        if doc.purchase_order_id:
            pol = doc.purchase_order.lines.filter(item=ln.item).first()
            if pol:
                pol.received_qty += ln.qty
                pol.save(update_fields=["received_qty"])
    doc.recalc()
    if doc.purchase_order_id:
        po = doc.purchase_order
        po.status = "received" if all(l.received_qty >= l.qty for l in po.lines.all()) else "partial"
        po.save(update_fields=["status"])
    jl = [(k, v, 0, {}) for k, v in inv_totals.items()]
    jl.append(("vat_in", doc.vat, 0, {}))
    jl.append(("ap", 0, doc.total, {"supplier": doc.supplier}))
    post_journal(doc.date, f"استلام مواد {doc.supplier.name}", "goodsreceipts", doc.no, jl)
    return _set_status(doc, "posted", user, True)


@transaction.atomic
def supplier_payment_post(doc, user, data):
    need(doc, "draft")
    post_journal(doc.date, f"سداد مورد {doc.supplier.name}", "supplierpayments", doc.no,
                 [("ap", doc.amount, 0, {"supplier": doc.supplier}), (method_account(doc.method), 0, doc.amount, {})])
    return _set_status(doc, "posted", user, True)


# --------------------------------------------------------------------------- quality
@transaction.atomic
def qc_decide(doc, user, result):
    if doc.result not in ("pending", "hold"):
        err("تم اتخاذ قرار الفحص مسبقاً", "Inspection already decided")
    doc.result = result
    doc.inspector = user if getattr(user, "is_authenticated", False) else None
    doc.status = "done" if result != "hold" else "draft"
    doc.approved_at = timezone.now()
    doc.save()
    if doc.lot_id and doc.stage == "incoming":
        doc.lot.status = result
        doc.lot.save(update_fields=["status"])
    po = doc.production_order
    if po:
        if doc.stage == "blend":
            po.status = {"approved": "blend_approved", "hold": "hold", "rejected": "cancelled"}[result]
            po.save(update_fields=["status"])
        elif doc.stage == "final":
            if result == "approved":
                finish_production(po, user)
            else:
                po.status = "hold" if result == "hold" else "cancelled"
                po.save(update_fields=["status"])
    return doc


def qc_approve(doc, user, data):
    return qc_decide(doc, user, "approved")


def qc_hold(doc, user, data):
    return qc_decide(doc, user, "hold")


def qc_reject(doc, user, data):
    return qc_decide(doc, user, "rejected")


# ------------------------------------------------------------------------ production
def bom_approve(doc, user, data):
    need(doc, "draft")
    if not doc.lines.filter(stage="blend").exists():
        err("قائمة المواد بدون مكونات خلط", "BOM has no blend components")
    m.BOM.objects.filter(product=doc.product, status="approved").exclude(id=doc.id).update(status="obsolete")
    return _set_status(doc, "approved", user, True)


def _component_source(item, order):
    """Where a component is drawn from: tanks for base oils, otherwise the warehouse kind."""
    kinds = {"base_oil": ["tank", "raw"], "additive": ["additive", "raw"], "packaging": ["packaging", "raw"],
             "consumable": ["packaging", "raw"]}.get(item.kind, ["raw"])
    branch_ids = list(m.Branch.objects.filter(is_factory=True).values_list("id", flat=True))
    whs = list(m.Warehouse.objects.filter(kind__in=kinds, branch_id__in=branch_ids, active=True).order_by("kind", "code"))
    return whs


def _issue_component(order, item, qty, stage):
    ref = ("productionorders", order.id, order.no)
    left, cost = q(qty), D0
    for wh in _component_source(item, order):
        avail = balance(item, wh, approved_only=True)
        if avail <= 0:
            continue
        take = min(avail, left)
        for lot, tq, uc in issue(item, wh, take, ref, note=stage):
            m.ProductionConsumption.objects.create(order=order, stage=stage, item=item, lot=lot, warehouse=wh,
                                                   planned_qty=qty, qty=tq, unit_cost=uc)
            cost += tq * uc
        left -= take
        if left <= 0:
            break
    if left > 0:
        err(f"مخزون معتمد غير كافٍ من {item.name} (ينقص {left:.2f})",
            f"Not enough approved stock of {item.code} (short {left:.2f})")
    return cost


def _check_availability(order, stage, qty):
    short = []
    for ln in order.bom.lines.filter(stage=stage).select_related("item"):
        need_q = ln.qty * q(qty) * (1 + ln.scrap_pct / 100)
        have = sum(balance(ln.item, wh, approved_only=True) for wh in _component_source(ln.item, order))
        if have < need_q:
            short.append(f"{ln.item.name}: {have:.2f}/{need_q:.2f}")
    return short


def mo_release(doc, user, data):
    need(doc, "draft")
    if doc.bom.status != "approved" or doc.bom.product_id != doc.product_id:
        err("يجب ربط أمر الإنتاج بقائمة مواد معتمدة لنفس المنتج", "Order must reference an approved BOM of the same product")
    if doc.qty_planned <= 0:
        err("الكمية المخططة يجب أن تكون أكبر من صفر", "Planned quantity must be > 0")
    short = _check_availability(doc, "blend", doc.qty_planned) + _check_availability(doc, "pack", doc.qty_planned)
    if short:
        err("نقص في المواد: " + "، ".join(short), "Material shortage: " + ", ".join(short))
    if not doc.batch_no:
        doc.batch_no = m.Sequence.take(f"B{timezone.localdate():%y%m}")
    doc.save(update_fields=["batch_no"])
    return _set_status(doc, "released", user, True)


@transaction.atomic
def mo_blend(doc, user, data):
    """Issue base oils from tanks and additives, then send blend for QC."""
    need(doc, "released")
    cost = D0
    for ln in doc.bom.lines.filter(stage="blend").select_related("item"):
        cost += _issue_component(doc, ln.item, ln.qty * doc.qty_planned * (1 + ln.scrap_pct / 100), "blend")
    doc.material_cost = round(cost, 2)
    doc.started_at = timezone.now()
    doc.status = "blend_qc"
    doc.save(update_fields=["material_cost", "started_at", "status"])
    m.QCInspection.objects.create(stage="blend", production_order=doc, note=f"{doc.batch_no} {doc.product.name}")
    return doc


@transaction.atomic
def mo_fill(doc, user, data):
    """Issue packaging for produced + rejected units and send to final QC."""
    need(doc, "blend_approved")
    produced = q(data.get("qty_produced", doc.qty_produced) or doc.qty_planned)
    rejected = q(data.get("qty_rejected", doc.qty_rejected))
    if produced <= 0:
        err("أدخل الكمية المنتجة", "Enter produced quantity")
    cost = D0
    for ln in doc.bom.lines.filter(stage="pack").select_related("item"):
        cost += _issue_component(doc, ln.item, ln.qty * (produced + rejected), "pack")
    doc.qty_produced, doc.qty_rejected = produced, rejected
    doc.packaging_cost = round(cost, 2)
    doc.status = "final_qc"
    doc.save(update_fields=["qty_produced", "qty_rejected", "packaging_cost", "status"])
    m.QCInspection.objects.create(stage="final", production_order=doc, note=f"{doc.batch_no} {doc.product.name}")
    return doc


def finish_production(doc, user):
    need(doc, "final_qc")
    company = m.Company.objects.first()
    liters = doc.qty_produced * (doc.product.pack_size_l or 1)
    doc.conversion_cost = round(liters * (company.conversion_cost_per_liter if company else D0), 2)
    doc.total_cost = doc.material_cost + doc.packaging_cost + doc.conversion_cost
    doc.unit_cost = doc.total_cost / doc.qty_produced
    fg = doc.fg_warehouse or m.Warehouse.objects.filter(kind="fg").first()
    lot = m.Lot.objects.create(item=doc.product, lot_no=doc.batch_no or m.Sequence.take("FG"), status="approved",
                               mfg_date=timezone.localdate(), unit_cost=doc.unit_cost, production_order=doc)
    receive(doc.product, fg, doc.qty_produced, lot, doc.unit_cost, ("productionorders", doc.id, doc.no))
    update_avg_cost(doc.product, doc.qty_produced, doc.unit_cost)
    raw = sum(c.qty * c.unit_cost for c in doc.consumptions.filter(item__kind__in=["base_oil", "additive"]))
    pack = sum(c.qty * c.unit_cost for c in doc.consumptions.exclude(item__kind__in=["base_oil", "additive"]))
    post_journal(timezone.localdate(), f"إنتاج {doc.product.name} دفعة {lot.lot_no}", "productionorders", doc.no, [
        ("inv_fg", doc.total_cost, 0, {}), ("inv_raw", 0, raw, {}), ("inv_pack", 0, pack, {}),
        ("conversion_applied", 0, doc.conversion_cost, {})])
    doc.finished_at = timezone.now()
    doc.status = "done"
    doc.save()
    return doc


def mo_cancel(doc, user, data):
    need(doc, "draft", "released", "hold")
    return _set_status(doc, "cancelled", user)


# ----------------------------------------------------------------------- transfers
@transaction.atomic
def transfer_send(doc, user, data):
    need(doc, "draft", "approved")
    if doc.from_warehouse_id == doc.to_warehouse_id:
        err("المستودع المصدر والهدف متطابقان", "Source and destination are the same")
    ref = ("stocktransfers", doc.id, doc.no)
    new_lines = []
    for ln in list(doc.lines.select_related("item", "lot")):
        parts = issue(ln.item, doc.from_warehouse, ln.qty, ref, lot=ln.lot, note="send")
        new_lines += [(ln.item, lot, tq) for lot, tq, _ in parts]
        ln.delete()
    for item, lot, tq in new_lines:  # keep exact lots on the document for receiving
        m.StockTransferLine.objects.create(doc=doc, item=item, lot=lot, qty=tq)
    doc.sent_at = timezone.now()
    doc.status = "sent"
    doc.save(update_fields=["sent_at", "status"])
    if data.get("auto_receive") or doc.kind in ("van_load", "van_return"):
        transfer_receive(doc, user, data)
    return doc


@transaction.atomic
def transfer_receive(doc, user, data):
    need(doc, "sent")
    ref = ("stocktransfers", doc.id, doc.no)
    for ln in doc.lines.select_related("item", "lot"):
        receive(ln.item, doc.to_warehouse, ln.qty, ln.lot, ln.lot.unit_cost if ln.lot else ln.item.avg_cost, ref, "receive")
    doc.received_at = timezone.now()
    return _set_status(doc, "received", user, True)


@transaction.atomic
def count_load(doc, user, data):
    need(doc, "draft")
    doc.lines.all().delete()
    rows = (m.StockMove.objects.filter(warehouse=doc.warehouse).values("item", "lot").annotate(s=Sum("qty")).exclude(s=0))
    for r in rows:
        m.StockCountLine.objects.create(doc=doc, item_id=r["item"], lot_id=r["lot"], system_qty=r["s"], counted_qty=r["s"])
    return doc


@transaction.atomic
def count_post(doc, user, data):
    need(doc, "draft", "approved")
    ref = ("stockcounts", doc.id, doc.no)
    total = D0
    for ln in doc.lines.select_related("item", "lot"):
        sysq = m.StockMove.objects.filter(warehouse=doc.warehouse, item=ln.item, lot=ln.lot).aggregate(s=Sum("qty"))["s"] or D0
        diff = ln.counted_qty - sysq
        if not diff:
            continue
        cost = ln.lot.unit_cost if ln.lot else ln.item.avg_cost
        _move(ln.item, doc.warehouse, diff, ln.lot, cost, ref, "count")
        total += diff * cost
        k = inv_account(ln.item)
        post_journal(doc.date, f"تسوية جرد {doc.no} {ln.item.name}", "stockcounts", doc.no,
                     [(k, max(diff * cost, 0), max(-diff * cost, 0), {}),
                      ("adjustments", max(-diff * cost, 0), max(diff * cost, 0), {})], doc.warehouse.branch)
    return _set_status(doc, "posted", user, True)


# --------------------------------------------------------------------------- sales
def customer_balance(customer):
    from django.db.models import F
    r = m.JournalLine.objects.filter(customer=customer, account__code=ACC["ar"]).aggregate(d=Sum("debit"), c=Sum("credit"))
    return (r["d"] or D0) - (r["c"] or D0)


def supplier_balance(supplier):
    r = m.JournalLine.objects.filter(supplier=supplier, account__code=ACC["ap"]).aggregate(d=Sum("debit"), c=Sum("credit"))
    return (r["c"] or D0) - (r["d"] or D0)


def price_for(customer, item):
    sp = m.CustomerPrice.objects.filter(customer=customer, item=item).first()
    return sp.price if sp else item.sale_price


def zatca_qr(company, ts, total, vat):
    def tlv(tag, val):
        b = str(val).encode("utf-8")
        return bytes([tag, len(b)]) + b
    data = tlv(1, company.name) + tlv(2, company.vat_no) + tlv(3, ts.isoformat()) + tlv(4, f"{total:.2f}") + tlv(5, f"{vat:.2f}")
    return base64.b64encode(data).decode()


@transaction.atomic
def invoice_post(doc, user, data):
    need(doc, "draft")
    lines = list(doc.lines.select_related("item"))
    if not lines:
        err("الفاتورة بدون أصناف", "Invoice has no lines")
    for ln in lines:
        if ln.unit_price < ln.item.min_price and not user.can("sales", "approve"):
            err(f"سعر {ln.item.name} أقل من الحد الأدنى", f"Price of {ln.item.code} below minimum")
    doc.recalc()
    doc.refresh_from_db()
    if doc.payment_type == "credit":
        if doc.customer.kind != "credit":
            err("العميل نقدي ولا يسمح له بالبيع الآجل", "Cash customer cannot buy on credit")
        if doc.customer.credit_limit and customer_balance(doc.customer) + doc.total > doc.customer.credit_limit:
            err("تجاوز الحد الائتماني للعميل", "Customer credit limit exceeded")
    ref = ("salesinvoices", doc.id, doc.no)
    cost = D0
    for ln in lines:
        parts = issue(ln.item, doc.warehouse, ln.qty, ref)
        lc = sum(tq * uc for _, tq, uc in parts)
        ln.unit_cost = lc / ln.qty if ln.qty else 0
        ln.save(update_fields=["unit_cost"])
        cost += lc
    doc.cost_total = round(cost, 2)
    branch = doc.branch or doc.warehouse.branch
    doc.branch = branch
    sm = doc.salesman
    x = {"customer": doc.customer, "salesman": sm, "branch": branch}
    jl = [("ar", doc.total, 0, x), ("sales", 0, doc.subtotal - doc.discount, x), ("vat_out", 0, doc.vat, x),
          ("cogs", cost, 0, x), ("inv_fg", 0, cost, x)]
    if doc.payment_type == "cash":
        jl += [(method_account("cash", sm), doc.total, 0, x), ("ar", 0, doc.total, x)]
        doc.paid = doc.total
    post_journal(doc.date, f"فاتورة مبيعات {doc.customer.name}", "salesinvoices", doc.no, jl, branch)
    company = m.Company.objects.first()
    ts = timezone.now()
    doc.uuid = str(uuid.uuid4())
    prev = m.SalesInvoice.objects.exclude(invoice_hash="").order_by("-id").values_list("invoice_hash", flat=True).first() or ""
    doc.invoice_hash = base64.b64encode(hashlib.sha256(f"{prev}|{doc.no}|{doc.total}|{ts.isoformat()}".encode()).digest()).decode()
    doc.qr = zatca_qr(company, ts, doc.total, doc.vat) if company else ""
    doc.status = "posted"
    doc.approved_at = ts
    doc.save()
    return doc


@transaction.atomic
def invoice_cancel(doc, user, data):
    need(doc, "draft")
    return _set_status(doc, "cancelled", user)


@transaction.atomic
def return_post(doc, user, data):
    need(doc, "draft")
    lines = list(doc.lines.select_related("item"))
    if not lines:
        err("لا توجد أصناف", "No lines")
    doc.recalc()
    doc.refresh_from_db()
    ref = ("salesreturns", doc.id, doc.no)
    cost = D0
    for ln in lines:
        lot = None
        if doc.invoice_id:
            mv = m.StockMove.objects.filter(ref_type="salesinvoices", ref_id=doc.invoice_id, item=ln.item).first()
            lot = mv.lot if mv else None
        if lot is None:
            lot = m.Lot.objects.filter(item=ln.item, status="approved").order_by("-id").first()
        uc = lot.unit_cost if lot else ln.item.avg_cost
        receive(ln.item, doc.warehouse, ln.qty, lot, uc, ref)
        cost += ln.qty * uc
    doc.cost_total = round(cost, 2)
    branch = doc.branch or doc.warehouse.branch
    x = {"customer": doc.customer, "salesman": doc.salesman, "branch": branch}
    jl = [("sales_returns", doc.subtotal, 0, x), ("vat_out", doc.vat, 0, x), ("ar", 0, doc.total, x),
          ("inv_fg", cost, 0, x), ("cogs", 0, cost, x)]
    if doc.refund_method == "cash":
        jl += [("ar", doc.total, 0, x), (method_account("cash", doc.salesman), 0, doc.total, x)]
    post_journal(doc.date, f"مرتجع مبيعات {doc.customer.name}", "salesreturns", doc.no, jl, branch)
    doc.branch = branch
    doc.status = "posted"
    doc.save()
    return doc


@transaction.atomic
def receipt_post(doc, user, data):
    need(doc, "draft")
    x = {"customer": doc.customer, "salesman": doc.salesman, "branch": doc.branch or doc.customer.branch}
    post_journal(doc.date, f"تحصيل من {doc.customer.name}", "customerreceipts", doc.no,
                 [(method_account(doc.method, doc.salesman), doc.amount, 0, x), ("ar", 0, doc.amount, x)], x["branch"])
    return _set_status(doc, "posted", user, True)


def salesman_custody(salesman):
    r = m.JournalLine.objects.filter(salesman=salesman, account__code=ACC["custody"]).aggregate(d=Sum("debit"), c=Sum("credit"))
    return (r["d"] or D0) - (r["c"] or D0)


@transaction.atomic
def handover_post(doc, user, data):
    need(doc, "draft")
    if doc.amount > salesman_custody(doc.salesman):
        err("المبلغ أكبر من عهدة المندوب النقدية", "Amount exceeds salesman cash custody")
    x = {"salesman": doc.salesman, "branch": doc.branch or doc.salesman.branch}
    post_journal(doc.date, f"توريد نقدية {doc.salesman}", "cashhandovers", doc.no,
                 [("cash", doc.amount, 0, {"branch": x["branch"]}), ("custody", 0, doc.amount, x)], x["branch"])
    return _set_status(doc, "posted", user, True)


# ---------------------------------------------------------------------- accounting
def je_post(doc, user, data):
    need(doc, "draft")
    lines = list(doc.lines.all())
    dr = sum(l.debit for l in lines)
    cr = sum(l.credit for l in lines)
    if not lines or dr != cr:
        err(f"القيد غير متوازن (مدين {dr} دائن {cr})", f"Entry not balanced (Dr {dr} / Cr {cr})")
    doc.total = dr
    doc.save(update_fields=["total"])
    return _set_status(doc, "posted", user, True)


@transaction.atomic
def expense_post(doc, user, data):
    need(doc, "draft")
    je = m.JournalEntry.objects.create(date=doc.date, memo=doc.description or doc.account.name, source="expenses",
                                       ref_no=doc.no, branch=doc.branch, status="posted", total=doc.amount + doc.vat)
    m.JournalLine.objects.create(doc=je, account=doc.account, debit=doc.amount, branch=doc.branch)
    if doc.vat:
        m.JournalLine.objects.create(doc=je, account=acc("vat_in"), debit=doc.vat, branch=doc.branch)
    m.JournalLine.objects.create(doc=je, account=doc.paid_from, credit=doc.amount + doc.vat, branch=doc.branch)
    return _set_status(doc, "posted", user, True)


# ------------------------------------------------------------------------------- HR
def leave_approve(doc, user, data):
    need(doc, "draft")
    return _set_status(doc, "approved", user, True)


def leave_reject(doc, user, data):
    need(doc, "draft")
    return _set_status(doc, "rejected", user)


@transaction.atomic
def payroll_generate(doc, user, data):
    need(doc, "draft")
    doc.lines.all().delete()
    total = D0
    for e in m.Employee.objects.filter(active=True):
        allow = e.housing + e.transport + e.other_allowance
        gosi = round((e.basic_salary + e.housing) * e.gosi_pct / 100, 2)
        absent = m.Attendance.objects.filter(employee=e, status="absent", date__year=doc.year, date__month=doc.month).count()
        ded = round((e.basic_salary + allow) / 30 * absent, 2)
        net = e.basic_salary + allow - ded - gosi
        m.PayrollLine.objects.create(doc=doc, employee=e, basic=e.basic_salary, allowances=allow, deductions=ded, gosi=gosi, net=net)
        total += net
    doc.total = total
    doc.save(update_fields=["total"])
    return doc


def payroll_approve(doc, user, data):
    need(doc, "draft")
    if not doc.lines.exists():
        err("ولّد مسير الرواتب أولاً", "Generate payroll lines first")
    return _set_status(doc, "approved", user, True)


@transaction.atomic
def payroll_post(doc, user, data):
    need(doc, "approved")
    lines = list(doc.lines.all())
    gross = sum(l.basic + l.allowances + l.overtime - l.deductions for l in lines)
    gosi = sum(l.gosi for l in lines)
    net = sum(l.net for l in lines)
    post_journal(doc.date, f"رواتب {doc.month}/{doc.year}", "payrollruns", doc.no,
                 [("salaries", gross, 0, {}), ("gosi_payable", 0, gosi, {}), ("salaries_payable", 0, net, {})])
    return _set_status(doc, "posted", user)


# --------------------------------------------------------------------------- assets
@transaction.atomic
def run_depreciation(user, data):
    total = D0
    for a in m.Asset.objects.filter(status="active"):
        if not a.life_years:
            continue
        monthly = round((a.cost - a.salvage_value) / (a.life_years * 12), 2)
        monthly = min(monthly, a.cost - a.salvage_value - a.accumulated_dep)
        if monthly <= 0:
            continue
        a.accumulated_dep += monthly
        a.save(update_fields=["accumulated_dep"])
        total += monthly
    if total:
        post_journal(timezone.localdate(), "إهلاك شهري للأصول", "assets", "", [("depreciation", total, 0, {}), ("acc_dep", 0, total, {})])
    return {"total": total}


def maintenance_close(doc, user, data):
    need(doc, "draft")
    return _set_status(doc, "done", user, True)


ACTIONS = {
    "purchaserequisitions": {"submit": pr_submit, "approve": pr_approve, "reject": pr_reject, "create_po": pr_to_po},
    "purchaseorders": {"approve": po_approve, "create_grn": po_to_grn, "cancel": po_cancel},
    "goodsreceipts": {"post": grn_post},
    "supplierpayments": {"post": supplier_payment_post},
    "qcinspections": {"approve": qc_approve, "hold": qc_hold, "reject": qc_reject},
    "boms": {"approve": bom_approve},
    "productionorders": {"release": mo_release, "blend": mo_blend, "fill": mo_fill, "cancel": mo_cancel},
    "stocktransfers": {"send": transfer_send, "receive": transfer_receive},
    "stockcounts": {"load": count_load, "post": count_post},
    "salesinvoices": {"post": invoice_post, "cancel": invoice_cancel},
    "salesreturns": {"post": return_post},
    "customerreceipts": {"post": receipt_post},
    "cashhandovers": {"post": handover_post},
    "journalentries": {"post": je_post},
    "expenses": {"post": expense_post},
    "leaverequests": {"approve": leave_approve, "reject": leave_reject},
    "payrollruns": {"generate": payroll_generate, "approve": payroll_approve, "post": payroll_post},
    "maintenanceorders": {"close": maintenance_close},
}
COLLECTION_ACTIONS = {"assets": {"depreciate": run_depreciation}}
