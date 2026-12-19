"""SAM ERP data model for SAMA Oil.

Sections: core, inventory, purchasing, quality, production, sales, accounting, hr, assets.
"""
from decimal import Decimal

from django.contrib.auth.models import AbstractUser
from django.db import models, transaction
from django.utils import timezone

D0 = Decimal("0")


def dec(max_digits=16, places=3, **kw):
    kw.setdefault("default", 0)
    return models.DecimalField(max_digits=max_digits, decimal_places=places, **kw)


def money(**kw):
    return dec(16, 2, **kw)


def fk(to, null=True, related_name="+", on_delete=models.PROTECT, **kw):
    return models.ForeignKey(to, on_delete=on_delete, null=null, blank=null, related_name=related_name, **kw)


class Named(models.Model):
    code = models.CharField(max_length=40, unique=True, blank=True)
    name = models.CharField(max_length=200)
    name_en = models.CharField(max_length=200, blank=True)
    active = models.BooleanField(default=True)

    class Meta:
        abstract = True
        ordering = ["code"]

    def __str__(self):
        return f"{self.code} - {self.name}" if self.code else self.name


class Sequence(models.Model):
    prefix = models.CharField(max_length=20, unique=True)
    next_value = models.PositiveIntegerField(default=1)

    @classmethod
    def take(cls, prefix):
        with transaction.atomic():
            seq, _ = cls.objects.select_for_update().get_or_create(prefix=prefix)
            val = seq.next_value
            seq.next_value += 1
            seq.save(update_fields=["next_value"])
        return f"{prefix}-{val:05d}"


class Document(models.Model):
    """Base for numbered documents with a workflow status."""
    PREFIX = "DOC"
    no = models.CharField(max_length=30, unique=True, blank=True)
    date = models.DateField(default=timezone.localdate)
    status = models.CharField(max_length=20, default="draft")
    note = models.TextField(blank=True)
    created_by = fk("erp.User")
    created_at = models.DateTimeField(auto_now_add=True)
    approved_by = fk("erp.User")
    approved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        abstract = True
        ordering = ["-date", "-id"]

    def save(self, *a, **kw):
        if not self.no:
            self.no = Sequence.take(self.PREFIX)
        if not self.created_by_id:
            from .middleware import get_current_user
            u = get_current_user()
            if u is not None and getattr(u, "is_authenticated", False):
                self.created_by = u
        super().save(*a, **kw)

    def __str__(self):
        return self.no


class Totals(models.Model):
    subtotal = money()
    discount = money()
    vat = money()
    total = money()

    class Meta:
        abstract = True

    def recalc(self):
        sub = vat = disc = D0
        for ln in self.lines.all():
            gross = (ln.qty or D0) * (ln.unit_price or D0)
            d = gross * (getattr(ln, "discount_pct", D0) or D0) / 100
            net = gross - d
            v = net * (ln.vat_rate or D0) / 100
            sub += gross
            disc += d
            vat += v
        self.subtotal, self.discount = round(sub, 2), round(disc, 2)
        self.vat = round(vat, 2)
        self.total = round(sub - disc + vat, 2)
        type(self).objects.filter(pk=self.pk).update(subtotal=self.subtotal, discount=self.discount, vat=self.vat, total=self.total)


# --------------------------------------------------------------------------- core
class Company(models.Model):
    name = models.CharField(max_length=200, default="شركة زيوت سما")
    name_en = models.CharField(max_length=200, default="SAMA Oil Company")
    vat_no = models.CharField(max_length=20, default="300000000000003")
    cr_no = models.CharField(max_length=20, blank=True)
    address = models.CharField(max_length=300, blank=True)
    phone = models.CharField(max_length=40, blank=True)
    email = models.CharField(max_length=120, blank=True)
    currency = models.CharField(max_length=5, default="SAR")
    default_vat = dec(5, 2, default=15)
    conversion_cost_per_liter = dec(10, 3, default=Decimal("0.350"))

    def __str__(self):
        return self.name


class Branch(Named):
    city = models.CharField(max_length=80, blank=True)
    is_factory = models.BooleanField(default=False)
    phone = models.CharField(max_length=40, blank=True)
    address = models.CharField(max_length=300, blank=True)


class Role(Named):
    permissions = models.JSONField(default=dict, blank=True,
                                   help_text='{"module": ["view","add","change","delete","approve"]} or {"*": [...]}')
    all_branches = models.BooleanField(default=False)


class User(AbstractUser):
    full_name = models.CharField(max_length=150, blank=True)
    role = fk(Role)
    branch = fk(Branch)
    phone = models.CharField(max_length=40, blank=True)
    language = models.CharField(max_length=2, default="ar", choices=[("ar", "العربية"), ("en", "English")])
    van = fk("erp.Warehouse", help_text="Van warehouse for salesmen")
    commission_pct = dec(5, 2, default=0)

    def __str__(self):
        return self.full_name or self.username

    def perms_for(self, module):
        if self.is_superuser:
            return {"view", "add", "change", "delete", "approve"}
        if not self.role:
            return set()
        p = self.role.permissions or {}
        return set(p.get("*", [])) | set(p.get(module, []))

    def can(self, module, action):
        return action in self.perms_for(module)


class AuditLog(models.Model):
    at = models.DateTimeField(auto_now_add=True)
    user = fk(User)
    action = models.CharField(max_length=30)
    model = models.CharField(max_length=60)
    object_id = models.CharField(max_length=40)
    object_repr = models.CharField(max_length=200, blank=True)
    changes = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["-at"]


# ---------------------------------------------------------------------- inventory
ITEM_KINDS = [("base_oil", "زيت أساس"), ("additive", "إضافات"), ("packaging", "مواد تعبئة"),
              ("consumable", "مستهلكات"), ("finished", "منتج تام"), ("spare", "قطع غيار")]
FAMILIES = [("gasoline", "زيت محركات بنزين"), ("diesel", "زيت محركات ديزل"), ("hydraulic", "زيت هيدروليك"),
            ("gear", "زيت تروس"), ("other", "أخرى")]


class Unit(Named):
    pass


class ItemCategory(Named):
    kind = models.CharField(max_length=20, choices=ITEM_KINDS, default="finished")


class Item(Named):
    kind = models.CharField(max_length=20, choices=ITEM_KINDS, default="finished")
    category = fk(ItemCategory)
    unit = fk(Unit)
    family = models.CharField(max_length=20, choices=FAMILIES, blank=True)
    viscosity_grade = models.CharField(max_length=40, blank=True)
    api_spec = models.CharField(max_length=40, blank=True)
    pack_size_l = dec(10, 3, help_text="Liters per sales unit")
    units_per_carton = models.PositiveIntegerField(default=1)
    barcode = models.CharField(max_length=60, blank=True)
    std_cost = dec(14, 4)
    avg_cost = dec(14, 4)
    sale_price = money()
    min_price = money()
    vat_rate = dec(5, 2, default=15)
    reorder_level = dec()
    requires_qc = models.BooleanField(default=True)
    shelf_life_days = models.PositiveIntegerField(default=0)


WH_KINDS = [("raw", "مستودع مواد خام"), ("additive", "مستودع إضافات"), ("packaging", "مستودع تعبئة"),
            ("tank", "خزان"), ("blend", "خزان خلط/تعبئة"), ("fg", "مستودع منتج تام"),
            ("branch", "مستودع فرع"), ("van", "مستودع سيارة مندوب"), ("other", "أخرى")]


class Warehouse(Named):
    kind = models.CharField(max_length=20, choices=WH_KINDS, default="branch")
    branch = fk(Branch)
    capacity = dec(help_text="Tank capacity (L)")
    allowed_item = fk(Item, help_text="Tanks: only this material")
    salesman = fk(User)
    vehicle = fk("erp.Vehicle")


LOT_STATUS = [("quarantine", "حجر"), ("approved", "معتمد"), ("hold", "معلق"), ("rejected", "مرفوض")]


class Lot(models.Model):
    lot_no = models.CharField(max_length=40, unique=True)
    item = fk(Item, null=False)
    supplier_lot = models.CharField(max_length=60, blank=True)
    supplier = fk("erp.Supplier")
    status = models.CharField(max_length=20, choices=LOT_STATUS, default="quarantine")
    mfg_date = models.DateField(null=True, blank=True)
    expiry_date = models.DateField(null=True, blank=True)
    unit_cost = dec(14, 4)
    production_order = fk("erp.ProductionOrder")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-id"]

    def __str__(self):
        return self.lot_no


class StockMove(models.Model):
    date = models.DateTimeField(default=timezone.now)
    item = fk(Item, null=False, related_name="moves")
    warehouse = fk(Warehouse, null=False, related_name="moves")
    lot = fk(Lot, related_name="moves")
    qty = dec()
    unit_cost = dec(14, 4)
    ref_type = models.CharField(max_length=40, blank=True)
    ref_id = models.IntegerField(null=True, blank=True)
    ref_no = models.CharField(max_length=40, blank=True)
    note = models.CharField(max_length=200, blank=True)
    user = fk(User)

    class Meta:
        ordering = ["-date", "-id"]
        indexes = [models.Index(fields=["item", "warehouse", "lot"])]


class StockTransfer(Document):
    PREFIX = "TRF"
    KINDS = [("transfer", "تحويل"), ("van_load", "تحميل سيارة"), ("van_return", "مرتجع سيارة")]
    kind = models.CharField(max_length=20, choices=KINDS, default="transfer")
    from_warehouse = fk(Warehouse, null=False)
    to_warehouse = fk(Warehouse, null=False)
    sent_at = models.DateTimeField(null=True, blank=True)
    received_at = models.DateTimeField(null=True, blank=True)


class StockTransferLine(models.Model):
    doc = models.ForeignKey(StockTransfer, on_delete=models.CASCADE, related_name="lines")
    item = fk(Item, null=False)
    qty = dec()
    lot = fk(Lot, help_text="Leave empty for automatic FIFO")


class StockCount(Document):
    PREFIX = "CNT"
    warehouse = fk(Warehouse, null=False)
    reason = models.CharField(max_length=200, blank=True)


class StockCountLine(models.Model):
    doc = models.ForeignKey(StockCount, on_delete=models.CASCADE, related_name="lines")
    item = fk(Item, null=False)
    lot = fk(Lot)
    system_qty = dec()
    counted_qty = dec()


# --------------------------------------------------------------------- purchasing
class Supplier(Named):
    CATS = [("base_oil", "زيوت أساس"), ("additive", "إضافات"), ("packaging", "تعبئة وتغليف"),
            ("services", "خدمات"), ("other", "أخرى")]
    category = models.CharField(max_length=20, choices=CATS, default="other")
    vat_no = models.CharField(max_length=20, blank=True)
    phone = models.CharField(max_length=40, blank=True)
    email = models.CharField(max_length=120, blank=True)
    city = models.CharField(max_length=80, blank=True)
    country = models.CharField(max_length=80, default="السعودية")
    address = models.CharField(max_length=300, blank=True)
    payment_terms_days = models.PositiveIntegerField(default=30)
    approved = models.BooleanField(default=True)


class PurchaseRequisition(Document):
    PREFIX = "PR"
    branch = fk(Branch)
    required_date = models.DateField(null=True, blank=True)


class PurchaseRequisitionLine(models.Model):
    doc = models.ForeignKey(PurchaseRequisition, on_delete=models.CASCADE, related_name="lines")
    item = fk(Item, null=False)
    qty = dec()
    note = models.CharField(max_length=200, blank=True)


class PurchaseOrder(Document, Totals):
    PREFIX = "PO"
    supplier = fk(Supplier, null=False)
    requisition = fk(PurchaseRequisition)
    expected_date = models.DateField(null=True, blank=True)


class PurchaseOrderLine(models.Model):
    doc = models.ForeignKey(PurchaseOrder, on_delete=models.CASCADE, related_name="lines")
    item = fk(Item, null=False)
    qty = dec()
    unit_price = dec(14, 4)
    vat_rate = dec(5, 2, default=15)
    received_qty = dec()


class GoodsReceipt(Document, Totals):
    PREFIX = "GRN"
    supplier = fk(Supplier, null=False)
    purchase_order = fk(PurchaseOrder)
    warehouse = fk(Warehouse, null=False)
    supplier_invoice_no = models.CharField(max_length=60, blank=True)


class GoodsReceiptLine(models.Model):
    doc = models.ForeignKey(GoodsReceipt, on_delete=models.CASCADE, related_name="lines")
    item = fk(Item, null=False)
    qty = dec()
    unit_price = dec(14, 4)
    vat_rate = dec(5, 2, default=15)
    warehouse = fk(Warehouse, help_text="Override destination, e.g. a tank")
    supplier_lot = models.CharField(max_length=60, blank=True)
    expiry_date = models.DateField(null=True, blank=True)
    lot = fk(Lot)


PAY_METHODS = [("cash", "نقدي"), ("bank", "تحويل بنكي"), ("cheque", "شيك"), ("card", "شبكة/بطاقة")]


class SupplierPayment(Document):
    PREFIX = "SPAY"
    supplier = fk(Supplier, null=False)
    amount = money()
    method = models.CharField(max_length=20, choices=PAY_METHODS, default="bank")
    reference = models.CharField(max_length=80, blank=True)


# ------------------------------------------------------------------------ quality
QC_STAGES = [("incoming", "فحص المواد الواردة"), ("blend", "فحص الخلطة"), ("final", "فحص المنتج النهائي")]
QC_RESULTS = [("pending", "قيد الفحص"), ("approved", "معتمد"), ("hold", "معلق"), ("rejected", "مرفوض")]


class QCInspection(Document):
    PREFIX = "QC"
    stage = models.CharField(max_length=20, choices=QC_STAGES, default="incoming")
    lot = fk(Lot)
    production_order = fk("erp.ProductionOrder")
    result = models.CharField(max_length=20, choices=QC_RESULTS, default="pending")
    appearance = models.CharField(max_length=80, blank=True)
    viscosity_40 = dec(10, 2, null=True, blank=True, default=None)
    viscosity_100 = dec(10, 2, null=True, blank=True, default=None)
    viscosity_index = dec(10, 1, null=True, blank=True, default=None)
    flash_point = dec(10, 1, null=True, blank=True, default=None)
    pour_point = dec(10, 1, null=True, blank=True, default=None)
    density = dec(10, 4, null=True, blank=True, default=None)
    tbn = dec(10, 2, null=True, blank=True, default=None)
    water_ppm = dec(10, 1, null=True, blank=True, default=None)
    inspector = fk(User)


# --------------------------------------------------------------------- production
class BOM(Document):
    PREFIX = "BOM"
    product = fk(Item, null=False)
    revision = models.CharField(max_length=10, default="A")


class BOMLine(models.Model):
    STAGES = [("blend", "خلط"), ("pack", "تعبئة")]
    doc = models.ForeignKey(BOM, on_delete=models.CASCADE, related_name="lines")
    item = fk(Item, null=False)
    stage = models.CharField(max_length=10, choices=STAGES, default="blend")
    qty = dec(14, 5, help_text="Quantity per 1 unit of product")
    scrap_pct = dec(5, 2, default=0)


PO_STATUS = ["draft", "released", "blend_qc", "blend_approved", "final_qc", "done", "hold", "cancelled"]


class ProductionOrder(Document):
    PREFIX = "MO"
    product = fk(Item, null=False)
    bom = fk(BOM, null=False)
    qty_planned = dec()
    qty_produced = dec()
    qty_rejected = dec()
    blend_tank = fk(Warehouse)
    fg_warehouse = fk(Warehouse)
    batch_no = models.CharField(max_length=40, blank=True)
    material_cost = money()
    packaging_cost = money()
    conversion_cost = money()
    total_cost = money()
    unit_cost = dec(14, 4)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)


class ProductionConsumption(models.Model):
    order = models.ForeignKey(ProductionOrder, on_delete=models.CASCADE, related_name="consumptions")
    stage = models.CharField(max_length=10, default="blend")
    item = fk(Item, null=False)
    lot = fk(Lot)
    warehouse = fk(Warehouse)
    planned_qty = dec()
    qty = dec()
    unit_cost = dec(14, 4)

    class Meta:
        ordering = ["id"]


# -------------------------------------------------------------------------- sales
class Customer(Named):
    KINDS = [("cash", "نقدي"), ("credit", "آجل")]
    SEGMENTS = [("workshop", "ورشة"), ("station", "محطة وقود"), ("retail", "محل قطع غيار"),
                ("fleet", "أسطول/شركة"), ("distributor", "موزع"), ("other", "أخرى")]
    kind = models.CharField(max_length=10, choices=KINDS, default="cash")
    segment = models.CharField(max_length=20, choices=SEGMENTS, default="workshop")
    branch = fk(Branch)
    salesman = fk(User)
    vat_no = models.CharField(max_length=20, blank=True)
    cr_no = models.CharField(max_length=20, blank=True)
    phone = models.CharField(max_length=40, blank=True)
    city = models.CharField(max_length=80, blank=True)
    address = models.CharField(max_length=300, blank=True)
    credit_limit = money()
    payment_terms_days = models.PositiveIntegerField(default=0)
    discount_pct = dec(5, 2, default=0)


class CustomerPrice(models.Model):
    customer = fk(Customer, null=False)
    item = fk(Item, null=False)
    price = money()

    class Meta:
        unique_together = [("customer", "item")]


class SalesInvoice(Document, Totals):
    PREFIX = "INV"
    customer = fk(Customer, null=False)
    branch = fk(Branch)
    warehouse = fk(Warehouse, null=False)
    salesman = fk(User)
    payment_type = models.CharField(max_length=10, choices=[("cash", "نقدي"), ("credit", "آجل")], default="cash")
    paid = money()
    cost_total = money()
    uuid = models.CharField(max_length=40, blank=True)
    invoice_hash = models.CharField(max_length=100, blank=True)
    qr = models.TextField(blank=True)


class SalesInvoiceLine(models.Model):
    doc = models.ForeignKey(SalesInvoice, on_delete=models.CASCADE, related_name="lines")
    item = fk(Item, null=False)
    qty = dec()
    unit_price = money()
    discount_pct = dec(5, 2, default=0)
    vat_rate = dec(5, 2, default=15)
    unit_cost = dec(14, 4)


class SalesReturn(Document, Totals):
    PREFIX = "RET"
    customer = fk(Customer, null=False)
    invoice = fk(SalesInvoice)
    warehouse = fk(Warehouse, null=False)
    salesman = fk(User)
    branch = fk(Branch)
    refund_method = models.CharField(max_length=10, choices=[("credit", "خصم من الرصيد"), ("cash", "نقدي")], default="credit")
    cost_total = money()


class SalesReturnLine(models.Model):
    doc = models.ForeignKey(SalesReturn, on_delete=models.CASCADE, related_name="lines")
    item = fk(Item, null=False)
    qty = dec()
    unit_price = money()
    vat_rate = dec(5, 2, default=15)


class CustomerReceipt(Document):
    PREFIX = "RCV"
    customer = fk(Customer, null=False)
    salesman = fk(User)
    branch = fk(Branch)
    amount = money()
    method = models.CharField(max_length=20, choices=PAY_METHODS, default="cash")
    reference = models.CharField(max_length=80, blank=True)


class CashHandover(Document):
    PREFIX = "CHO"
    salesman = fk(User, null=False)
    branch = fk(Branch)
    amount = money()


class SalesTarget(models.Model):
    salesman = fk(User, null=False)
    year = models.PositiveIntegerField(default=2026)
    month = models.PositiveIntegerField(default=1)
    target_amount = money()

    class Meta:
        unique_together = [("salesman", "year", "month")]
        ordering = ["-year", "-month"]


# --------------------------------------------------------------------- accounting
ACC_TYPES = [("asset", "أصول"), ("liability", "خصوم"), ("equity", "حقوق ملكية"),
             ("income", "إيرادات"), ("expense", "مصروفات")]


class Account(Named):
    type = models.CharField(max_length=20, choices=ACC_TYPES)
    parent = fk("self")
    is_group = models.BooleanField(default=False)


class JournalEntry(Document):
    PREFIX = "JE"
    memo = models.CharField(max_length=250, blank=True)
    source = models.CharField(max_length=40, blank=True)
    ref_no = models.CharField(max_length=40, blank=True)
    branch = fk(Branch)
    total = money()


class JournalLine(models.Model):
    doc = models.ForeignKey(JournalEntry, on_delete=models.CASCADE, related_name="lines")
    account = fk(Account, null=False)
    debit = money()
    credit = money()
    branch = fk(Branch)
    customer = fk(Customer)
    supplier = fk(Supplier)
    salesman = fk(User)
    note = models.CharField(max_length=200, blank=True)


class Expense(Document):
    PREFIX = "EXP"
    branch = fk(Branch)
    account = fk(Account, null=False)
    paid_from = fk(Account, null=False)
    amount = money()
    vat = money()
    description = models.CharField(max_length=250, blank=True)
    vehicle = fk("erp.Vehicle")


# ----------------------------------------------------------------------------- HR
class Department(Named):
    pass


class Employee(Named):
    user = fk(User)
    department = fk(Department)
    branch = fk(Branch)
    job_title = models.CharField(max_length=100, blank=True)
    nationality = models.CharField(max_length=60, blank=True)
    id_no = models.CharField(max_length=30, blank=True)
    phone = models.CharField(max_length=40, blank=True)
    hire_date = models.DateField(null=True, blank=True)
    basic_salary = money()
    housing = money()
    transport = money()
    other_allowance = money()
    gosi_pct = dec(5, 2, default=Decimal("9.75"))
    iban = models.CharField(max_length=40, blank=True)


class Attendance(models.Model):
    STATUSES = [("present", "حاضر"), ("absent", "غائب"), ("late", "متأخر"), ("leave", "إجازة")]
    employee = fk(Employee, null=False)
    date = models.DateField(default=timezone.localdate)
    check_in = models.TimeField(null=True, blank=True)
    check_out = models.TimeField(null=True, blank=True)
    status = models.CharField(max_length=10, choices=STATUSES, default="present")

    class Meta:
        ordering = ["-date"]


class LeaveRequest(Document):
    PREFIX = "LV"
    KINDS = [("annual", "سنوية"), ("sick", "مرضية"), ("unpaid", "بدون راتب"), ("other", "أخرى")]
    employee = fk(Employee, null=False)
    kind = models.CharField(max_length=10, choices=KINDS, default="annual")
    start_date = models.DateField(default=timezone.localdate)
    end_date = models.DateField(default=timezone.localdate)
    days = models.PositiveIntegerField(default=1)


class PayrollRun(Document):
    PREFIX = "PAY"
    year = models.PositiveIntegerField(default=2026)
    month = models.PositiveIntegerField(default=1)
    total = money()


class PayrollLine(models.Model):
    doc = models.ForeignKey(PayrollRun, on_delete=models.CASCADE, related_name="lines")
    employee = fk(Employee, null=False)
    basic = money()
    allowances = money()
    overtime = money()
    deductions = money()
    gosi = money()
    net = money()


# ------------------------------------------------------------------ assets / fleet
class Asset(Named):
    CATS = [("machine", "آلات ومعدات"), ("tank", "خزانات"), ("vehicle", "سيارات"), ("building", "مباني"),
            ("it", "أجهزة حاسب"), ("furniture", "أثاث")]
    category = models.CharField(max_length=20, choices=CATS, default="machine")
    branch = fk(Branch)
    serial_no = models.CharField(max_length=60, blank=True)
    purchase_date = models.DateField(null=True, blank=True)
    cost = money()
    salvage_value = money()
    life_years = models.PositiveIntegerField(default=5)
    accumulated_dep = money()
    status = models.CharField(max_length=20, choices=[("active", "فعال"), ("maintenance", "صيانة"), ("disposed", "مستبعد")], default="active")


class Vehicle(Named):
    plate_no = models.CharField(max_length=20, blank=True)
    model = models.CharField(max_length=60, blank=True)
    year = models.PositiveIntegerField(null=True, blank=True)
    branch = fk(Branch)
    driver = fk(User)
    asset = fk(Asset)
    odometer = models.PositiveIntegerField(default=0)
    insurance_expiry = models.DateField(null=True, blank=True)
    registration_expiry = models.DateField(null=True, blank=True)


class VehicleLog(models.Model):
    KINDS = [("fuel", "وقود"), ("maintenance", "صيانة"), ("tires", "إطارات"), ("other", "أخرى")]
    vehicle = fk(Vehicle, null=False)
    date = models.DateField(default=timezone.localdate)
    kind = models.CharField(max_length=20, choices=KINDS, default="fuel")
    amount = money()
    liters = dec(10, 2)
    odometer = models.PositiveIntegerField(default=0)
    note = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ["-date"]


class MaintenanceOrder(Document):
    PREFIX = "MNT"
    KINDS = [("preventive", "وقائية"), ("breakdown", "عطل"), ("inspection", "فحص")]
    asset = fk(Asset)
    vehicle = fk(Vehicle)
    kind = models.CharField(max_length=20, choices=KINDS, default="preventive")
    description = models.CharField(max_length=250, blank=True)
    cost = money()
    next_due = models.DateField(null=True, blank=True)
