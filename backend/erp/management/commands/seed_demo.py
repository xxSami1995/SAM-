"""Load SAMA Oil demo data: master data, users per role and real transactions run through the workflows.

Usage: python manage.py seed_demo [--reset]
"""
import datetime as dt
import random
from decimal import Decimal as D

from django.core.management import BaseCommand, call_command
from django.utils import timezone

from erp import models as m, services as s
from erp.middleware import set_current_user

PWD = "Sama@2026"
ALL = ["view", "add", "change", "delete", "approve"]


class Command(BaseCommand):
    help = "Seed SAM ERP with demo data"

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true", help="Flush the database first")

    def handle(self, *args, **o):
        if o["reset"]:
            call_command("flush", "--noinput")
        if m.Company.objects.exists():
            self.stdout.write("Data already exists (use --reset).")
            return
        random.seed(7)
        self.today = timezone.localdate()
        self.masters()
        self.transactions()
        self.stdout.write(self.style.SUCCESS("Demo data loaded. All demo users password: " + PWD))

    # ------------------------------------------------------------------ masters
    def masters(self):
        m.Company.objects.create(name="شركة زيوت سما", name_en="SAMA Oil Company", vat_no="310123456700003",
                                 cr_no="1010123456", address="المدينة الصناعية الثانية، الرياض", phone="920000000",
                                 email="info@samalube-oil.com")
        B = {}
        for code, name, en, city, fac in [
            ("FAC", "المصنع - الرياض", "Factory - Riyadh", "الرياض", True),
            ("RUH", "فرع الرياض", "Riyadh Branch", "الرياض", False),
            ("JED", "فرع جدة", "Jeddah Branch", "جدة", False),
            ("DMM", "فرع الدمام", "Dammam Branch", "الدمام", False),
            ("QAS", "فرع القصيم", "Qassim Branch", "بريدة", False),
            ("ABH", "فرع أبها", "Abha Branch", "أبها", False),
        ]:
            B[code] = m.Branch.objects.create(code=code, name=name, name_en=en, city=city, is_factory=fac)
        self.B = B

        roles = {
            "admin": ("مدير النظام", "System admin", {"*": ALL}, True),
            "gm": ("المدير العام", "General manager", {"*": ["view", "approve"]}, True),
            "factory_manager": ("مدير المصنع", "Factory manager", {"production": ALL, "quality": ALL, "inventory": ALL,
                                "purchasing": ["view", "add", "change", "approve"], "assets": ["view"], "reports": ["view"]}, False),
            "production": ("مشرف الإنتاج", "Production supervisor", {"production": ["view", "add", "change"], "inventory": ["view"], "quality": ["view"]}, False),
            "qc": ("مختبر الجودة", "QC lab", {"quality": ["view", "add", "change", "approve"], "inventory": ["view"], "production": ["view"]}, False),
            "purchasing": ("مسؤول المشتريات", "Purchasing officer", {"purchasing": ["view", "add", "change", "delete"], "inventory": ["view"]}, True),
            "storekeeper": ("أمين المستودع", "Storekeeper", {"inventory": ["view", "add", "change"], "purchasing": ["view", "add", "change"],
                            "production": ["view"]}, False),
            "sales_manager": ("مدير المبيعات", "Sales manager", {"sales": ALL, "inventory": ["view", "add", "change", "approve"],
                              "accounting": ["view"], "reports": ["view"], "assets": ["view"]}, True),
            "supervisor": ("مشرف الفرع", "Branch supervisor", {"sales": ["view", "add", "change", "approve"], "inventory": ["view", "add", "change"],
                           "hr": ["view"], "assets": ["view"]}, False),
            "salesman": ("مندوب مبيعات", "Salesman", {"sales": ["view", "add"], "inventory": ["view"]}, False),
            "accountant": ("المحاسب", "Accountant", {"accounting": ALL, "sales": ["view", "add", "change", "approve"],
                           "purchasing": ["view", "add", "change", "approve"], "hr": ["view"], "assets": ALL, "inventory": ["view"],
                           "reports": ["view"]}, True),
            "hr": ("الموارد البشرية", "HR officer", {"hr": ALL, "assets": ["view"]}, True),
        }
        R = {k: m.Role.objects.create(code=k, name=v[0], name_en=v[1], permissions=v[2], all_branches=v[3]) for k, v in roles.items()}

        def user(username, name, role, branch=None, **kw):
            u = m.User(username=username, full_name=name, role=R[role], branch=branch, **kw)
            u.set_password(PWD)
            u.save()
            return u
        self.admin = user("admin", "مدير النظام", "admin", is_superuser=True, is_staff=True)
        set_current_user(self.admin)
        user("gm", "المدير العام", "gm")
        user("factory", "م. خالد - مدير المصنع", "factory_manager", B["FAC"])
        user("production", "أحمد - مشرف الإنتاج", "production", B["FAC"])
        user("qc", "د. سارة - مختبر الجودة", "qc", B["FAC"])
        user("purchasing", "فهد - المشتريات", "purchasing", B["FAC"])
        user("store", "ماجد - أمين مستودع المصنع", "storekeeper", B["FAC"])
        user("salesmanager", "عبدالله - مدير المبيعات", "sales_manager")
        user("accountant", "محمد - المحاسب", "accountant")
        user("hr", "نورة - الموارد البشرية", "hr")
        self.sup = {c: user(f"sup_{c.lower()}", f"مشرف {B[c].name}", "supervisor", B[c]) for c in ["RUH", "JED", "DMM", "QAS", "ABH"]}
        salesmen = [("RUH", 1, "سعد"), ("RUH", 2, "تركي"), ("JED", 1, "ياسر"), ("JED", 2, "هاني"), ("DMM", 1, "علي"),
                    ("QAS", 1, "منصور"), ("ABH", 1, "عمر")]
        self.salesmen = []
        for c, n, nm in salesmen:
            self.salesmen.append(user(f"rep_{c.lower()}{n}", f"{nm} - مندوب {B[c].name}", "salesman", B[c], commission_pct=D("2.0")))

        # chart of accounts
        acc = [("1", "الأصول", "Assets", "asset", None, True), ("11", "النقدية والبنوك", "Cash & banks", "asset", "1", True),
               ("1101", "الصندوق الرئيسي", "Main cash", "asset", "11", False), ("1102", "البنك", "Bank", "asset", "11", False),
               ("1103", "عهدة نقدية المندوبين", "Salesman cash custody", "asset", "11", False),
               ("1201", "ذمم العملاء", "Accounts receivable", "asset", "1", False),
               ("13", "المخزون", "Inventory", "asset", "1", True), ("1301", "مخزون مواد خام", "Raw materials", "asset", "13", False),
               ("1302", "مخزون مواد تعبئة", "Packaging materials", "asset", "13", False),
               ("1303", "مخزون منتج تام", "Finished goods", "asset", "13", False),
               ("1401", "ضريبة المدخلات", "VAT input", "asset", "1", False), ("1501", "الأصول الثابتة", "Fixed assets", "asset", "1", False),
               ("1509", "مجمع الإهلاك", "Accumulated depreciation", "asset", "1", False),
               ("2", "الخصوم", "Liabilities", "liability", None, True), ("2101", "ذمم الموردين", "Accounts payable", "liability", "2", False),
               ("2201", "ضريبة المخرجات", "VAT output", "liability", "2", False), ("2301", "رواتب مستحقة", "Salaries payable", "liability", "2", False),
               ("2302", "التأمينات الاجتماعية المستحقة", "GOSI payable", "liability", "2", False),
               ("3", "حقوق الملكية", "Equity", "equity", None, True), ("3101", "رأس المال", "Capital", "equity", "3", False),
               ("3201", "الأرباح المبقاة", "Retained earnings", "equity", "3", False),
               ("4", "الإيرادات", "Income", "income", None, True), ("4101", "المبيعات", "Sales", "income", "4", False),
               ("4102", "مرتجعات المبيعات", "Sales returns", "income", "4", False),
               ("5", "المصروفات", "Expenses", "expense", None, True), ("5101", "تكلفة المبيعات", "Cost of goods sold", "expense", "5", False),
               ("5201", "انحرافات الإنتاج", "Production variance", "expense", "5", False),
               ("5202", "تكاليف تشغيل محملة على الإنتاج", "Conversion cost applied", "expense", "5", False),
               ("5301", "الرواتب والأجور", "Salaries", "expense", "5", False), ("5302", "مصروف الإهلاك", "Depreciation", "expense", "5", False),
               ("5303", "وقود وصيانة السيارات", "Vehicle fuel & maintenance", "expense", "5", False), ("5304", "الإيجارات", "Rent", "expense", "5", False),
               ("5305", "كهرباء ومياه", "Utilities", "expense", "5", False), ("5306", "مصروفات عمومية", "General expenses", "expense", "5", False),
               ("5307", "تسويات المخزون", "Inventory adjustments", "expense", "5", False),
               ("5308", "عمولات المندوبين", "Sales commissions", "expense", "5", False),
               ("5309", "مصاريف تشغيل المصنع", "Factory overheads", "expense", "5", False)]
        A = {}
        for code, name, en, t, parent, grp in acc:
            A[code] = m.Account.objects.create(code=code, name=name, name_en=en, type=t, parent=A.get(parent), is_group=grp)
        self.A = A

        U = {c: m.Unit.objects.create(code=c, name=n, name_en=e) for c, n, e in [
            ("L", "لتر", "Liter"), ("KG", "كيلوجرام", "Kilogram"), ("PC", "حبة", "Piece"), ("CTN", "كرتون", "Carton"),
            ("DRM", "برميل", "Drum"), ("ROLL", "رول", "Roll")]}
        CAT = {k: m.ItemCategory.objects.create(code=k.upper(), name=n, name_en=e, kind=k) for k, n, e in [
            ("base_oil", "زيوت أساس", "Base oils"), ("additive", "إضافات", "Additives"), ("packaging", "مواد تعبئة", "Packaging"),
            ("consumable", "مستهلكات", "Consumables"), ("finished", "منتجات تامة", "Finished products")]}

        def item(code, name, en, kind, unit, cost, **kw):
            return m.Item.objects.create(code=code, name=name, name_en=en, kind=kind, unit=U[unit], category=CAT.get(kind),
                                         std_cost=D(str(cost)), avg_cost=D(str(cost)), **kw)
        I = {}
        for code, n, e, cost in [("BO-SN150", "زيت أساس SN 150", "Base oil SN 150", 3.10), ("BO-SN500", "زيت أساس SN 500", "Base oil SN 500", 3.30),
                                 ("BO-BS", "زيت أساس برايت ستوك", "Bright Stock", 3.80), ("BO-150N", "زيت أساس 150N مجموعة II", "Group II 150N", 3.60),
                                 ("BO-500N", "زيت أساس 500N مجموعة II", "Group II 500N", 3.75), ("BO-PAO", "زيت تخليقي PAO", "PAO synthetic base stock", 9.50)]:
            I[code] = item(code, n, e, "base_oil", "L", cost, reorder_level=20000)
        for code, n, e, cost in [("AD-DET", "إضافة منظفة", "Detergent additive", 14), ("AD-DISP", "إضافة مشتتة", "Dispersant additive", 13),
                                 ("AD-ZDDP", "إضافة مضادة للتآكل ZDDP", "ZDDP anti-wear", 16), ("AD-AOX", "مضاد أكسدة", "Antioxidant", 18),
                                 ("AD-VII", "محسن مؤشر اللزوجة VII", "Viscosity index improver", 11), ("AD-PPD", "خافض نقطة الانسكاب PPD", "Pour point depressant", 15),
                                 ("AD-AF", "مضاد رغوة", "Anti-foam", 40), ("AD-RUST", "مانع صدأ", "Rust inhibitor", 17),
                                 ("AD-FM", "معدل احتكاك", "Friction modifier", 22), ("AD-EOP", "حزمة إضافات زيت محركات", "Engine-oil additive package", 15.5),
                                 ("AD-HAW", "حزمة إضافات هيدروليك مضادة للتآكل", "Hydraulic AW package", 13.5)]:
            I[code] = item(code, n, e, "additive", "KG", cost, reorder_level=500, shelf_life_days=730)
        for sz, bottle, cap, seal, label, carton in [("1", 0.95, 0.12, 0.05, 0.08, 1.6), ("4", 2.40, 0.18, 0.07, 0.15, 2.4), ("5", 2.80, 0.18, 0.07, 0.17, 2.6)]:
            I[f"PK-BTL{sz}"] = item(f"PK-BTL{sz}", f"عبوة بلاستيك {sz} لتر", f"{sz} L plastic bottle", "packaging", "PC", bottle, reorder_level=5000)
            I[f"PK-CAP{sz}"] = item(f"PK-CAP{sz}", f"غطاء عبوة {sz} لتر", f"{sz} L cap", "packaging", "PC", cap, reorder_level=5000)
            I[f"PK-SEAL{sz}"] = item(f"PK-SEAL{sz}", f"سيل حراري لغطاء {sz} لتر", f"{sz} L induction seal", "packaging", "PC", seal, reorder_level=5000)
            I[f"PK-LBL{sz}"] = item(f"PK-LBL{sz}", f"ملصق عبوة {sz} لتر", f"{sz} L bottle sticker", "packaging", "PC", label, reorder_level=5000)
            I[f"PK-CTN{sz}"] = item(f"PK-CTN{sz}", f"كرتون عبوات {sz} لتر", f"{sz} L bottle carton", "packaging", "PC", carton, reorder_level=1000)
        I["PK-DRM208"] = item("PK-DRM208", "برميل حديد 208 لتر", "208 L steel drum", "packaging", "PC", 85, reorder_level=50)
        I["PK-JC20"] = item("PK-JC20", "جالون 20 لتر", "20 L jerrican", "packaging", "PC", 9, reorder_level=200)
        I["PK-IBC"] = item("PK-IBC", "حاوية IBC 1000 لتر", "1,000 L IBC", "packaging", "PC", 650, reorder_level=5)
        for code, n, e, unit, cost in [("CN-TAPE", "شريط لاصق للكراتين", "Carton tape", "ROLL", 6), ("CN-SHRINK", "فيلم تغليف حراري", "Shrink film", "ROLL", 120),
                                       ("CN-STRETCH", "فيلم تغليف الطبليات", "Pallet stretch film", "ROLL", 85), ("CN-PAL1", "طبلية خشب 112×110", "Wooden pallet 112x110", "PC", 35),
                                       ("CN-PAL2", "طبلية خشب 115×120", "Wooden pallet 115x120", "PC", 38), ("CN-INK", "حبر طباعة التاريخ", "Date-printing ink", "L", 220),
                                       ("CN-CERT", "شهادة مواصفات المنتج", "Product certificate", "PC", 0.3)]:
            I[code] = item(code, n, e, "consumable", unit, cost, requires_qc=False)
        self.I = I

        # finished goods: (code, name, family, grade, api, pack L per bottle, bottles per carton, unit, price per L)
        fg = [
            ("FG-G530-1", "5W-30", "gasoline", "SN/CF", 1, 12, "CTN", 18), ("FG-G530-4", "5W-30", "gasoline", "SN/CF", 4, 6, "CTN", 17),
            ("FG-G530-5", "5W-30", "gasoline", "SN/CF", 5, 6, "CTN", 16.5), ("FG-G1030-1", "10W-30", "gasoline", "SN", 1, 12, "CTN", 14),
            ("FG-G1030-4", "10W-30", "gasoline", "SN", 4, 6, "CTN", 13.5), ("FG-G1030-20", "10W-30", "gasoline", "SN", 20, 1, "PC", 12.5),
            ("FG-D1540CH-4", "15W-40 CH-4", "diesel", "CH-4", 4, 6, "CTN", 11), ("FG-D1540CH-5", "15W-40 CH-4", "diesel", "CH-4", 5, 6, "CTN", 10.8),
            ("FG-D1540CH-208", "15W-40 CH-4", "diesel", "CH-4", 208, 1, "DRM", 9.5), ("FG-D1540CI-208", "15W-40 CI-4", "diesel", "CI-4", 208, 1, "DRM", 10.5),
            ("FG-D2050-4", "20W-50 CH-4", "diesel", "CH-4", 4, 6, "CTN", 10), ("FG-D2050-208", "20W-50 CH-4", "diesel", "CH-4", 208, 1, "DRM", 8.8),
            ("FG-H68-4", "Hydraulic 68", "hydraulic", "HM", 4, 6, "CTN", 9), ("FG-H68-208", "Hydraulic 68", "hydraulic", "HM", 208, 1, "DRM", 8),
            ("FG-H46-208", "Hydraulic 46", "hydraulic", "HM", 208, 1, "DRM", 8), ("FG-H37-4", "Hydraulic 37", "hydraulic", "HM", 4, 6, "CTN", 8.8),
        ]
        famname = {"gasoline": "زيت محرك بنزين", "diesel": "زيت محرك ديزل", "hydraulic": "زيت هيدروليك"}
        self.FG = []
        for code, grade, fam, api, size, per, unit, ppl in fg:
            liters = size * per
            pack = f"{per}×{size} لتر" if per > 1 else f"{size} لتر"
            pack_en = f"{per}x{size}L" if per > 1 else f"{size}L"
            price = round(D(str(ppl)) * liters, 0)
            it = item(code, f"سما {famname[fam]} {grade} - {pack}", f"SAMA {fam.title()} {grade} {pack_en}", "finished", unit,
                      round(float(price) * 0.62, 2), family=fam, viscosity_grade=grade, api_spec=api, pack_size_l=liters,
                      units_per_carton=per, sale_price=price, min_price=round(price * D("0.9"), 0), requires_qc=True,
                      barcode=f"628{random.randint(1000000000, 9999999999)}", reorder_level=50)
            self.FG.append((it, fam, size, per))

        # warehouses & tanks
        W = {}

        def wh(code, name, en, kind, branch, **kw):
            W[code] = m.Warehouse.objects.create(code=code, name=name, name_en=en, kind=kind, branch=branch, **kw)
            return W[code]
        wh("FAC-RAW", "مستودع المواد الخام", "Raw materials store", "raw", B["FAC"])
        wh("FAC-ADD", "مستودع الإضافات", "Additives store", "additive", B["FAC"])
        wh("FAC-PKG", "مستودع مواد التعبئة", "Packaging store", "packaging", B["FAC"])
        for i, (code, cap) in enumerate([("BO-SN150", 150000), ("BO-SN500", 150000), ("BO-BS", 60000), ("BO-150N", 150000),
                                          ("BO-500N", 120000), ("BO-PAO", 40000)], 1):
            wh(f"T-{i:02d}", f"خزان {I[code].name_en}", f"Tank {I[code].name_en}", "tank", B["FAC"], capacity=cap, allowed_item=I[code])
        wh("BLD-01", "خزان الخلط 1", "Blending kettle 1", "blend", B["FAC"], capacity=20000)
        wh("BLD-02", "خزان الخلط 2", "Blending kettle 2", "blend", B["FAC"], capacity=20000)
        wh("FAC-FG", "مستودع المنتج التام - المصنع", "Factory finished goods", "fg", B["FAC"])
        for c in ["RUH", "JED", "DMM", "QAS", "ABH"]:
            wh(f"WH-{c}", f"مستودع {B[c].name}", f"{B[c].name_en} warehouse", "branch", B[c])
        for i, u in enumerate(self.salesmen, 1):
            veh = m.Vehicle.objects.create(code=f"VH-{i:02d}", name=f"ايسوزو ان بي آر - {u.full_name.split(' ')[0]}", plate_no=f"أ ب ج {1000 + i}",
                                           model="Isuzu NPR", year=2024, branch=u.branch, driver=u, odometer=random.randint(15000, 90000),
                                           insurance_expiry=self.today + dt.timedelta(days=random.randint(20, 300)),
                                           registration_expiry=self.today + dt.timedelta(days=random.randint(20, 300)))
            v = wh(f"VAN-{u.branch.code}-{i:02d}", f"سيارة {u.full_name}", f"Van {u.username}", "van", u.branch, salesman=u, vehicle=veh)
            u.van = v
            u.save()
        self.W = W

        sup = [("SUP-BO1", "شركة الخليج لزيوت الأساس", "Gulf Base Oils Co.", "base_oil", "الجبيل"),
               ("SUP-BO2", "المؤسسة الوطنية للبتروكيماويات", "National Petrochem Est.", "base_oil", "ينبع"),
               ("SUP-AD1", "إضافات الشرق المحدودة", "Orient Additives Ltd.", "additive", "دبي"),
               ("SUP-AD2", "الشركة الدولية للكيماويات", "International Chemicals Co.", "additive", "الدمام"),
               ("SUP-PK1", "مصنع البلاستيك المتقدم", "Advanced Plastics Factory", "packaging", "الرياض"),
               ("SUP-PK2", "شركة الكرتون السعودي", "Saudi Carton Co.", "packaging", "جدة"),
               ("SUP-DR1", "مصنع البراميل الحديثة", "Modern Drums Factory", "packaging", "الدمام")]
        self.S = {c: m.Supplier.objects.create(code=c, name=n, name_en=e, category=cat, city=city, vat_no=f"3{random.randint(10**13, 10**14 - 1)}",
                                               phone=f"05{random.randint(10000000, 99999999)}") for c, n, e, cat, city in sup}

        names = ["ورشة النخبة", "محطة الواحة", "قطع غيار الأمانة", "مؤسسة السرعة للنقل", "ورشة الإتقان", "محطة الطريق السريع",
                 "مركز الخبراء للصيانة", "شركة الأسطول الذهبي", "قطع غيار الفهد", "موزع الشمال", "ورشة البركة", "محطة الريان"]
        segs = ["workshop", "station", "retail", "fleet", "workshop", "station", "workshop", "fleet", "retail", "distributor", "workshop", "station"]
        self.customers = []
        n = 1
        for c in ["RUH", "JED", "DMM", "QAS", "ABH"]:
            reps = [u for u in self.salesmen if u.branch.code == c]
            for k in range(6):
                idx = (n - 1) % len(names)
                credit = k % 2 == 0
                cu = m.Customer.objects.create(code=f"C-{n:04d}", name=f"{names[idx]} - {B[c].city}", kind="credit" if credit else "cash",
                                               segment=segs[idx], branch=B[c], salesman=reps[k % len(reps)], city=B[c].city,
                                               vat_no=f"3{random.randint(10**13, 10**14 - 1)}" if credit else "",
                                               phone=f"05{random.randint(10000000, 99999999)}", credit_limit=D(random.choice([20000, 30000, 50000])) if credit else 0,
                                               payment_terms_days=30 if credit else 0, discount_pct=D(random.choice([0, 0, 2, 3])))
                self.customers.append(cu)
                n += 1
        m.CustomerPrice.objects.create(customer=self.customers[0], item=self.FG[1][0], price=self.FG[1][0].sale_price - 15)

        deps = {c: m.Department.objects.create(code=c, name=n, name_en=e) for c, n, e in [
            ("ADM", "الإدارة", "Administration"), ("PRD", "الإنتاج", "Production"), ("QC", "الجودة", "Quality"),
            ("WH", "المستودعات", "Warehouses"), ("SAL", "المبيعات", "Sales"), ("FIN", "المالية", "Finance")]}
        dep_by_role = {"admin": "ADM", "gm": "ADM", "factory_manager": "PRD", "production": "PRD", "qc": "QC", "purchasing": "FIN",
                       "storekeeper": "WH", "sales_manager": "SAL", "supervisor": "SAL", "salesman": "SAL", "accountant": "FIN", "hr": "ADM"}
        for i, u in enumerate(m.User.objects.exclude(username="admin").order_by("id"), 1):
            basic = D(random.choice([4000, 5000, 6000, 8000, 12000]))
            m.Employee.objects.create(code=f"E-{i:03d}", name=u.full_name, user=u, department=deps[dep_by_role[u.role.code]],
                                      branch=u.branch or B["FAC"], job_title=u.role.name, nationality=random.choice(["سعودي", "مصري", "هندي", "باكستاني"]),
                                      hire_date=self.today - dt.timedelta(days=random.randint(100, 2000)), basic_salary=basic,
                                      housing=basic * D("0.25"), transport=D(500), iban=f"SA{random.randint(10**21, 10**22 - 1)}")
        for k in range(6):
            m.Employee.objects.create(code=f"E-1{k:02d}", name=f"عامل خط تعبئة {k + 1}", department=deps["PRD"], branch=B["FAC"],
                                      job_title="عامل إنتاج", nationality="هندي", basic_salary=D(2000), housing=D(500), transport=D(300),
                                      hire_date=self.today - dt.timedelta(days=400))
        for code, n, e, cat, cost, life in [("AS-001", "خط تعبئة آلي 1-5 لتر", "Automatic filling line 1-5L", "machine", 850000, 10),
                                            ("AS-002", "خزان خلط 20,000 لتر مع خلاط", "Blending kettle 20,000 L", "machine", 420000, 15),
                                            ("AS-003", "رافعة شوكية تويوتا", "Toyota forklift", "machine", 95000, 7),
                                            ("AS-004", "خزانات زيت أساس (6)", "Base oil tank farm (6)", "tank", 1800000, 20),
                                            ("AS-005", "أجهزة مختبر الجودة", "QC lab equipment", "machine", 260000, 8),
                                            ("AS-006", "أجهزة حاسب وطابعات", "Computers & printers", "it", 60000, 4)]:
            m.Asset.objects.create(code=code, name=n, name_en=e, category=cat, branch=B["FAC"], cost=D(cost), life_years=life,
                                   purchase_date=self.today - dt.timedelta(days=500), salvage_value=D(cost) * D("0.05"))
        m.MaintenanceOrder.objects.create(kind="preventive", asset=m.Asset.objects.get(code="AS-001"), description="صيانة دورية لخط التعبئة",
                                          cost=D(3500), next_due=self.today + dt.timedelta(days=30))
        for k, u in enumerate(self.salesmen):
            m.SalesTarget.objects.create(salesman=u, year=self.today.year, month=self.today.month, target_amount=D(random.choice([120000, 150000, 180000])))

    # ------------------------------------------------------------- transactions
    def transactions(self):
        I, W, S, A = self.I, self.W, self.S, self.A
        start = self.today - dt.timedelta(days=45)
        # opening capital
        s.post_journal(start, "رأس المال الافتتاحي", "opening", "OPEN", [("bank", D(5000000), 0, {}), ("capital", 0, D(5000000), {})])
        # 1) purchasing: one PO per supplier group, received and QC approved
        tank_for = {w.allowed_item_id: w for w in m.Warehouse.objects.filter(kind="tank")}
        groups = [
            (S["SUP-BO1"], [("BO-SN150", 90000), ("BO-SN500", 90000), ("BO-BS", 30000)]),
            (S["SUP-BO2"], [("BO-150N", 100000), ("BO-500N", 80000), ("BO-PAO", 20000)]),
            (S["SUP-AD1"], [("AD-EOP", 24000), ("AD-VII", 13000), ("AD-PPD", 900), ("AD-AF", 150)]),
            (S["SUP-AD2"], [("AD-HAW", 3000), ("AD-DET", 800), ("AD-DISP", 800), ("AD-ZDDP", 800), ("AD-AOX", 500), ("AD-RUST", 400), ("AD-FM", 300)]),
            (S["SUP-PK1"], [("PK-BTL1", 40000), ("PK-BTL4", 40000), ("PK-BTL5", 25000), ("PK-CAP1", 40000), ("PK-CAP4", 40000), ("PK-CAP5", 25000),
                            ("PK-SEAL1", 40000), ("PK-SEAL4", 40000), ("PK-SEAL5", 25000), ("PK-JC20", 1500)]),
            (S["SUP-PK2"], [("PK-LBL1", 40000), ("PK-LBL4", 40000), ("PK-LBL5", 25000), ("PK-CTN1", 4000), ("PK-CTN4", 7000), ("PK-CTN5", 4500),
                            ("CN-TAPE", 300), ("CN-PAL1", 300)]),
            (S["SUP-DR1"], [("PK-DRM208", 600), ("PK-IBC", 10)]),
        ]
        for sup, lines in groups:
            po = m.PurchaseOrder.objects.create(supplier=sup, date=start, expected_date=start + dt.timedelta(days=5))
            for code, qty in lines:
                m.PurchaseOrderLine.objects.create(doc=po, item=I[code], qty=qty, unit_price=I[code].std_cost, vat_rate=15)
            po.recalc()
            s.po_approve(po, self.admin, {})
            grn = s.po_to_grn(po, self.admin, {})
            grn.date = start + dt.timedelta(days=3)
            grn.supplier_invoice_no = f"INV-{random.randint(10000, 99999)}"
            grn.save()
            for ln in grn.lines.all():
                if ln.item.kind == "base_oil":
                    ln.warehouse = tank_for[ln.item_id]
                elif ln.item.kind == "additive":
                    ln.warehouse = W["FAC-ADD"]
                else:
                    ln.warehouse = W["FAC-PKG"]
                ln.supplier_lot = f"SL-{random.randint(1000, 9999)}"
                ln.save()
            s.grn_post(grn, self.admin, {})
        for qc in m.QCInspection.objects.filter(result="pending", stage="incoming"):
            qc.appearance, qc.viscosity_40, qc.flash_point = "صافي ولامع", D(random.randint(28, 110)), D(random.randint(200, 240))
            qc.save()
            s.qc_approve(qc, self.admin, {})
        # a second smaller delivery left in quarantine (pending QC) to demonstrate the hold
        po = m.PurchaseOrder.objects.create(supplier=S["SUP-AD1"], date=self.today - dt.timedelta(days=2))
        m.PurchaseOrderLine.objects.create(doc=po, item=I["AD-EOP"], qty=2000, unit_price=D("15.20"), vat_rate=15)
        po.recalc()
        s.po_approve(po, self.admin, {})
        grn = s.po_to_grn(po, self.admin, {})
        grn.lines.update(warehouse=W["FAC-ADD"], supplier_lot="SL-NEW-77")
        s.grn_post(grn, self.admin, {})
        m.PurchaseOrder.objects.create(supplier=S["SUP-PK2"], note="طلب كراتين إضافية - بانتظار الاعتماد")
        pr = m.PurchaseRequisition.objects.create(branch=self.B["FAC"], required_date=self.today + dt.timedelta(days=10), note="احتياج شهر يناير")
        m.PurchaseRequisitionLine.objects.create(doc=pr, item=I["BO-150N"], qty=50000)
        m.PurchaseRequisitionLine.objects.create(doc=pr, item=I["AD-EOP"], qty=5000)
        s.pr_submit(pr, self.admin, {})
        pay = m.SupplierPayment.objects.create(supplier=S["SUP-BO1"], amount=D(500000), method="bank", reference="TRX-88123", date=start + dt.timedelta(days=20))
        s.supplier_payment_post(pay, self.admin, {})

        # 2) BOMs
        base_mix = {"gasoline": [("BO-150N", 0.55), ("BO-PAO", 0.12), ("BO-SN150", 0.15)],
                    "diesel": [("BO-SN500", 0.55), ("BO-500N", 0.20), ("BO-BS", 0.10)],
                    "hydraulic": [("BO-SN150", 0.40), ("BO-SN500", 0.58)]}
        adds = {"gasoline": [("AD-EOP", 0.11), ("AD-VII", 0.06), ("AD-PPD", 0.003), ("AD-AF", 0.0005)],
                "diesel": [("AD-EOP", 0.10), ("AD-VII", 0.045), ("AD-PPD", 0.003), ("AD-AF", 0.0005)],
                "hydraulic": [("AD-HAW", 0.012), ("AD-PPD", 0.002), ("AD-AF", 0.0003)]}
        self.boms = {}
        for it, fam, size, per in self.FG:
            bom = m.BOM.objects.create(product=it, revision="A", note=f"تركيبة {it.viscosity_grade}")
            L = D(str(size * per))
            for code, frac in base_mix[fam] + adds[fam]:
                m.BOMLine.objects.create(doc=bom, item=I[code], stage="blend", qty=round(L * D(str(frac)), 5))
            if size in (1, 4, 5):
                for p in ("BTL", "CAP", "SEAL", "LBL"):
                    m.BOMLine.objects.create(doc=bom, item=I[f"PK-{p}{size}"], stage="pack", qty=per)
                m.BOMLine.objects.create(doc=bom, item=I[f"PK-CTN{size}"], stage="pack", qty=1)
                m.BOMLine.objects.create(doc=bom, item=I["CN-TAPE"], stage="pack", qty=D("0.01"))
            elif size == 20:
                m.BOMLine.objects.create(doc=bom, item=I["PK-JC20"], stage="pack", qty=1)
            elif size == 208:
                m.BOMLine.objects.create(doc=bom, item=I["PK-DRM208"], stage="pack", qty=1)
            s.bom_approve(bom, self.admin, {})
            self.boms[it.id] = bom

        # 3) production orders run end-to-end
        plan = {"FG-G530-1": 500, "FG-G530-4": 900, "FG-G530-5": 500, "FG-G1030-1": 400, "FG-G1030-4": 700, "FG-G1030-20": 150,
                "FG-D1540CH-4": 900, "FG-D1540CH-5": 600, "FG-D1540CH-208": 60, "FG-D1540CI-208": 40, "FG-D2050-4": 600,
                "FG-D2050-208": 40, "FG-H68-4": 300, "FG-H68-208": 40, "FG-H46-208": 30, "FG-H37-4": 200}
        fg_items = {it.code: it for it, *_ in self.FG}
        for k, (code, qty) in enumerate(plan.items()):
            it = fg_items[code]
            mo = m.ProductionOrder.objects.create(product=it, bom=self.boms[it.id], qty_planned=qty, date=start + dt.timedelta(days=5 + k // 3),
                                                  blend_tank=W["BLD-01" if k % 2 else "BLD-02"], fg_warehouse=W["FAC-FG"])
            s.mo_release(mo, self.admin, {})
            s.mo_blend(mo, self.admin, {})
            qc = m.QCInspection.objects.get(production_order=mo, stage="blend")
            qc.viscosity_40, qc.viscosity_100, qc.flash_point, qc.tbn = D("68.5"), D("11.2"), D(226), D("8.1")
            qc.save()
            s.qc_approve(qc, self.admin, {})
            mo.refresh_from_db()
            rej = max(1, qty // 200)
            s.mo_fill(mo, self.admin, {"qty_produced": qty - rej, "qty_rejected": rej})
            s.qc_approve(m.QCInspection.objects.get(production_order=mo, stage="final"), self.admin, {})
        # orders in progress to show the workflow
        mo = m.ProductionOrder.objects.create(product=fg_items["FG-G530-4"], bom=self.boms[fg_items["FG-G530-4"].id], qty_planned=400,
                                              blend_tank=W["BLD-01"], fg_warehouse=W["FAC-FG"])
        s.mo_release(mo, self.admin, {})
        s.mo_blend(mo, self.admin, {})
        mo = m.ProductionOrder.objects.create(product=fg_items["FG-D1540CH-4"], bom=self.boms[fg_items["FG-D1540CH-4"].id], qty_planned=300,
                                              blend_tank=W["BLD-02"], fg_warehouse=W["FAC-FG"])
        s.mo_release(mo, self.admin, {})
        m.ProductionOrder.objects.create(product=fg_items["FG-H68-208"], bom=self.boms[fg_items["FG-H68-208"].id], qty_planned=20,
                                         fg_warehouse=W["FAC-FG"], note="أمر جديد - مسودة")

        # 4) distribution: factory FG -> branches
        share = {"RUH": D("0.30"), "JED": D("0.25"), "DMM": D("0.20"), "QAS": D("0.12"), "ABH": D("0.10")}
        initial = {it.id: s.balance(it, W["FAC-FG"], approved_only=True) for it, *_ in self.FG}
        for c, sh in share.items():
            tr = m.StockTransfer.objects.create(kind="transfer", from_warehouse=W["FAC-FG"], to_warehouse=W[f"WH-{c}"], date=start + dt.timedelta(days=14))
            for it, *_ in self.FG:
                q = int(initial[it.id] * sh)
                if q > 0:
                    m.StockTransferLine.objects.create(doc=tr, item=it, qty=q)
            s.transfer_send(tr, self.admin, {})
            if c != "ABH":
                s.transfer_receive(tr, self.admin, {})
        # 5) van loads
        for u in self.salesmen:
            br = W[f"WH-{u.branch.code}"]
            tr = m.StockTransfer.objects.create(kind="van_load", from_warehouse=br, to_warehouse=u.van, date=start + dt.timedelta(days=15))
            for it, fam, size, per in self.FG:
                if size <= 20:
                    avail = s.balance(it, br, approved_only=True)
                    q = int(min(avail * D("0.3"), 60))
                    if q > 0:
                        m.StockTransferLine.objects.create(doc=tr, item=it, qty=q)
            if tr.lines.exists():
                s.transfer_send(tr, self.admin, {})
        # 6) sales over the last 30 days
        for day in range(30, -1, -1):
            d = self.today - dt.timedelta(days=day)
            for u in self.salesmen:
                for _ in range(random.randint(0, 2)):
                    custs = [c for c in self.customers if c.salesman_id == u.id]
                    cu = random.choice(custs)
                    stock = [(it, s.balance(it, u.van, approved_only=True)) for it, *_ in self.FG]
                    stock = [(it, b) for it, b in stock if b >= 2]
                    if not stock:
                        continue
                    inv = m.SalesInvoice.objects.create(customer=cu, warehouse=u.van, branch=u.branch, salesman=u, date=d,
                                                        payment_type="credit" if cu.kind == "credit" and random.random() < 0.7 else "cash")
                    for it, b in random.sample(stock, min(len(stock), random.randint(1, 3))):
                        m.SalesInvoiceLine.objects.create(doc=inv, item=it, qty=random.randint(1, min(int(b), 5)),
                                                          unit_price=s.price_for(cu, it), discount_pct=cu.discount_pct, vat_rate=it.vat_rate)
                    try:
                        s.invoice_post(inv, self.admin, {})
                    except Exception:
                        inv.delete()
            # branch counter sales (drums) by supervisors
            if day % 3 == 0:
                for c in ["RUH", "JED", "DMM"]:
                    cu = random.choice([x for x in self.customers if x.branch.code == c and x.kind == "credit"])
                    drums = [(it, s.balance(it, W[f"WH-{c}"], approved_only=True)) for it, fam, size, per in self.FG if size == 208]
                    drums = [(it, b) for it, b in drums if b >= 2]
                    if drums:
                        it, b = random.choice(drums)
                        inv = m.SalesInvoice.objects.create(customer=cu, warehouse=W[f"WH-{c}"], branch=self.B[c], date=d, payment_type="credit")
                        m.SalesInvoiceLine.objects.create(doc=inv, item=it, qty=min(2, int(b)), unit_price=it.sale_price, vat_rate=15)
                        try:
                            s.invoice_post(inv, self.admin, {})
                        except Exception:
                            inv.delete()
        # collections and cash handovers
        for cu in self.customers:
            bal = s.customer_balance(cu)
            if cu.kind == "credit" and bal > 1000:
                r = m.CustomerReceipt.objects.create(customer=cu, salesman=cu.salesman, branch=cu.branch, amount=round(bal * D("0.4"), 0),
                                                     method=random.choice(["cash", "bank"]), date=self.today - dt.timedelta(days=random.randint(0, 10)))
                s.receipt_post(r, self.admin, {})
        for u in self.salesmen:
            cust = s.salesman_custody(u)
            if cust > 0:
                h = m.CashHandover.objects.create(salesman=u, branch=u.branch, amount=round(cust * D("0.8"), 0), date=self.today - dt.timedelta(days=1))
                s.handover_post(h, self.admin, {})
        # a sales return
        inv = m.SalesInvoice.objects.filter(status="posted", salesman__isnull=False).first()
        if inv:
            ln = inv.lines.first()
            ret = m.SalesReturn.objects.create(customer=inv.customer, invoice=inv, warehouse=inv.warehouse, salesman=inv.salesman, branch=inv.branch,
                                               refund_method="credit", note="عبوات تالفة")
            m.SalesReturnLine.objects.create(doc=ret, item=ln.item, qty=1, unit_price=ln.unit_price, vat_rate=ln.vat_rate)
            s.return_post(ret, self.admin, {})
        # draft van return
        u = self.salesmen[0]
        st = [(it, s.balance(it, u.van, approved_only=True)) for it, *_ in self.FG]
        st = [(it, b) for it, b in st if b >= 3]
        if st:
            tr = m.StockTransfer.objects.create(kind="van_return", from_warehouse=u.van, to_warehouse=W["WH-RUH"], note="مرتجع نهاية الأسبوع")
            m.StockTransferLine.objects.create(doc=tr, item=st[0][0], qty=2)

        # 7) expenses
        for c in ["FAC", "RUH", "JED", "DMM", "QAS", "ABH"]:
            for acc_code, amt, desc in [("5304", 15000 if c != "FAC" else 45000, "إيجار شهري"), ("5305", 2500 if c != "FAC" else 18000, "فاتورة كهرباء")]:
                e = m.Expense.objects.create(branch=self.B[c], account=A[acc_code], paid_from=A["1102"], amount=D(amt), vat=round(D(amt) * D("0.15"), 2),
                                             description=desc, date=self.today - dt.timedelta(days=random.randint(1, 15)))
                s.expense_post(e, self.admin, {})
        for v in m.Vehicle.objects.all():
            for k in range(3):
                amt = D(random.randint(150, 300))
                m.VehicleLog.objects.create(vehicle=v, kind="fuel", amount=amt, liters=round(amt / D("2.33"), 2),
                                            odometer=v.odometer + 300 * k, date=self.today - dt.timedelta(days=10 - 3 * k))
        # 8) HR: attendance, leave, payroll for last month
        emps = list(m.Employee.objects.all())
        for k in range(5):
            d = self.today - dt.timedelta(days=k)
            for e in emps:
                m.Attendance.objects.create(employee=e, date=d, check_in=dt.time(7, random.randint(0, 40)), check_out=dt.time(16, random.randint(0, 30)),
                                            status=random.choice(["present"] * 9 + ["late"]))
        m.LeaveRequest.objects.create(employee=emps[3], kind="annual", start_date=self.today + dt.timedelta(days=7),
                                      end_date=self.today + dt.timedelta(days=14), days=7)
        last = self.today.replace(day=1) - dt.timedelta(days=1)
        pr = m.PayrollRun.objects.create(year=last.year, month=last.month, date=last)
        s.payroll_generate(pr, self.admin, {})
        s.payroll_approve(pr, self.admin, {})
        s.payroll_post(pr, self.admin, {})
        s.run_depreciation(self.admin, {})
