"""Generic REST API generated from the registry, plus auth, schema, search, import/export and backup."""
import csv
import io
import json
from decimal import Decimal, InvalidOperation

from django.contrib.auth import authenticate
from django.core import management
from django.db import models as djm, transaction
from django.db.models import Q, Sum
from django.http import HttpResponse
from django.utils import timezone
from rest_framework import serializers, status, viewsets
from rest_framework.authtoken.models import Token
from rest_framework.decorators import action, api_view, permission_classes, parser_classes
from rest_framework.parsers import MultiPartParser, JSONParser
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.exceptions import PermissionDenied, ValidationError

from . import models as m, services as s
from .i18n import ACTIONS as ACTION_LABELS, STATUSES, field_label
from .middleware import set_current_user
from .registry import MENU, MODEL_TO_RES, MODULES, RESOURCES

LOOKUP_FIELDS = ["code", "no", "lot_no", "username", "plate_no", "name"]
SKIP = {"password", "last_login", "is_superuser", "groups", "user_permissions", "is_staff", "date_joined", "first_name", "last_name"}


# ----------------------------------------------------------------------- metadata
def ftype(f):
    if isinstance(f, djm.ForeignKey):
        return "fk"
    if f.choices:
        return "choice"
    return {djm.CharField: "text", djm.TextField: "textarea", djm.IntegerField: "int", djm.PositiveIntegerField: "int",
            djm.DecimalField: "decimal", djm.DateField: "date", djm.DateTimeField: "datetime", djm.TimeField: "time",
            djm.BooleanField: "bool", djm.JSONField: "json", djm.BigAutoField: "int", djm.EmailField: "text"}.get(type(f), "text")


def model_fields(model, names=None):
    out = []
    for f in model._meta.get_fields():
        if not getattr(f, "concrete", False) or f.auto_created and not f.primary_key:
            continue
        if f.name in SKIP and f.name != "password":
            continue
        if names is not None and f.name not in names:
            continue
        out.append(f)
    if names is not None:
        extra = [n for n in names if n == "password"]
        order = {n: i for i, n in enumerate(names)}
        out.sort(key=lambda f: order.get(f.name, 999))
    return out


def field_meta(f, readonly=()):
    t = ftype(f)
    ar, en = field_label(f.name, str(getattr(f, "verbose_name", f.name)))
    meta = {"name": f.name, "type": t, "label": [ar, en], "readonly": f.primary_key or f.name in readonly or not f.editable,
            "required": not (f.null or f.blank or f.has_default() or f.primary_key or t == "bool")}
    if f.name == "password":
        meta.update(type="password", required=False)
    if t == "choice":
        meta["choices"] = [[v, l] for v, l in f.choices]
    if t == "fk":
        meta["ref"] = MODEL_TO_RES.get(f.related_model)
    if f.help_text:
        meta["help"] = str(f.help_text)
    return meta


def user_perms(user, module):
    return sorted(user.perms_for(module))


def resource_schema(name, user):
    cfg = RESOURCES[name]
    model = cfg["model"]
    ro = set(cfg.get("readonly", []))
    names = cfg.get("fields")
    fields = [field_meta(f, ro) for f in model_fields(model, names) if f.name not in ("id",)]
    if name == "users":
        fields.insert(2, {"name": "password", "type": "password", "label": ["كلمة المرور", "Password"], "readonly": False, "required": False})
    sch = {"name": name, "label": cfg["label"], "module": cfg["module"], "list": cfg["list"], "filters": cfg.get("filters", []),
           "fields": fields, "perms": user_perms(user, cfg["module"]), "readonly_all": cfg.get("readonly_all", False),
           "actions": [{"name": a, "perm": p, "when": w, "label": ACTION_LABELS.get(a, (a, a))} for a, p, w in cfg.get("actions", [])],
           "collection_actions": [{"name": a, "perm": p, "label": ACTION_LABELS.get(a, (a, a))} for a, p in cfg.get("collection_actions", [])],
           "printable": cfg.get("printable", False), "extra": cfg.get("extra", []), "has_status": hasattr(model, "status")}
    if "lines" in cfg:
        lm = model._meta.get_field("lines").related_model
        sch["lines"] = [field_meta(f, cfg.get("lines_ro", [])) for f in model_fields(lm, cfg["lines"])]
    if "related" in cfg:
        sch["related"] = {}
        for rel, cols in cfg["related"].items():
            rm = model._meta.get_field(rel).related_model
            sch["related"][rel] = [field_meta(f, cols) for f in model_fields(rm, cols)]
    return sch


# ---------------------------------------------------------------------- serializers
def fk_repr(obj, fields, data):
    for f in fields:
        if isinstance(f, djm.ForeignKey):
            v = getattr(obj, f.name, None)
            data[f.name + "__str"] = str(v) if v is not None else ""


def make_line_serializer(lm, names):
    class LineSer(serializers.ModelSerializer):
        id = serializers.IntegerField(required=False)

        class Meta:
            model = lm
            fields = ["id"] + names

        def to_representation(self, obj):
            d = super().to_representation(obj)
            fk_repr(obj, model_fields(lm, names), d)
            return d
    return LineSer


def make_serializer(name):
    cfg = RESOURCES[name]
    model = cfg["model"]
    names = cfg.get("fields")
    ro = list(cfg.get("readonly", []))
    flist = ["id"] + [f.name for f in model_fields(model, names) if f.name not in ("id", "password")]
    line_ser = None
    if "lines" in cfg:
        lm = model._meta.get_field("lines").related_model
        line_ser = make_line_serializer(lm, cfg["lines"])

    attrs = {}
    if name == "users":
        attrs["password"] = serializers.CharField(write_only=True, required=False, allow_blank=True)
        flist.append("password")
    if line_ser:
        attrs["lines"] = line_ser(many=True, required=False)
        flist.append("lines")

    class Meta:
        pass
    Meta.model = model
    Meta.fields = flist
    Meta.read_only_fields = [f for f in ro if f in flist]

    def to_representation(self, obj):
        d = serializers.ModelSerializer.to_representation(self, obj)
        fk_repr(obj, model_fields(model, names), d)
        if "status" in d and d["status"] in STATUSES:
            d["status__str"] = STATUSES[d["status"]]
        if "balance" in cfg.get("extra", []):
            d["balance"] = balance_of(name, obj)
        for rel, cols in cfg.get("related", {}).items():
            rm = model._meta.get_field(rel).related_model
            fl = model_fields(rm, cols)
            rows = []
            for r in getattr(obj, rel).all():
                rd = {c: getattr(r, c + "_id", None) if isinstance(rm._meta.get_field(c), djm.ForeignKey) else getattr(r, c) for c in cols}
                fk_repr(r, fl, rd)
                rows.append(rd)
            d[rel] = rows
        return d

    def save_lines(self, inst, lines):
        if lines is None:
            return
        if getattr(inst, "status", "draft") not in ("draft",):
            raise ValidationError({"detail": "لا يمكن تعديل بنود مستند مرحل / Cannot edit lines of a processed document"})
        inst.lines.all().delete()
        lm = model._meta.get_field("lines").related_model
        for ln in lines:
            ln.pop("id", None)
            lm.objects.create(doc=inst, **ln)
        if hasattr(inst, "recalc"):
            inst.recalc()

    def create(self, validated):
        lines = validated.pop("lines", None)
        pwd = validated.pop("password", None)
        inst = model(**validated)
        if pwd:
            inst.set_password(pwd)
        inst.save()
        save_lines(self, inst, lines)
        return inst

    def update(self, inst, validated):
        lines = validated.pop("lines", None)
        pwd = validated.pop("password", None)
        if getattr(inst, "status", "draft") not in ("draft", "active") and hasattr(inst, "no") and not set(validated) <= {"note", "qty_produced", "qty_rejected"}:
            if not isinstance(inst, (m.QCInspection, m.ProductionOrder)):
                raise ValidationError({"detail": "لا يمكن تعديل مستند معتمد أو مرحل / Cannot edit a processed document"})
        for k, v in validated.items():
            setattr(inst, k, v)
        if pwd:
            inst.set_password(pwd)
        inst.save()
        save_lines(self, inst, lines)
        return inst

    attrs.update(Meta=Meta, to_representation=to_representation, create=create, update=update)
    return type(f"{model.__name__}Serializer", (serializers.ModelSerializer,), attrs)


def balance_of(name, obj):
    if name == "customers":
        return s.customer_balance(obj)
    if name == "suppliers":
        return s.supplier_balance(obj)
    if name == "accounts":
        r = m.JournalLine.objects.filter(Q(account=obj) | Q(account__parent=obj)).aggregate(d=Sum("debit"), c=Sum("credit"))
        bal = (r["d"] or 0) - (r["c"] or 0)
        return bal if obj.type in ("asset", "expense") else -bal
    return None


# ------------------------------------------------------------------------- scoping
def scope_qs(qs, cfg, user):
    if user.is_superuser or (user.role and user.role.all_branches):
        pass
    elif cfg.get("scope") and user.branch_id:
        q = Q()
        for path in cfg["scope"].split("|"):
            q |= Q(**{path: user.branch_id})
            if path != "id":
                q |= Q(**{path + "__isnull": True})
        qs = qs.filter(q)
    if cfg.get("salesman") and user.role and user.role.code == "salesman":
        qs = qs.filter(**{cfg["salesman"]: user})
    return qs


def apply_filters(qs, cfg, params):
    model = cfg["model"]
    term = params.get("search", "").strip()
    if term:
        q = Q()
        for f in cfg["search"]:
            q |= Q(**{f + "__icontains": term})
        if term.isdigit():
            q |= Q(id=int(term))
        qs = qs.filter(q)
    names = {f.name for f in model._meta.get_fields() if getattr(f, "concrete", False)}
    for k, v in params.items():
        base = k.split("__")[0]
        if base in names and v not in ("", None) and k not in ("search", "page", "ordering"):
            qs = qs.filter(**{k: v})
    if params.get("date_from") and "date" in names:
        qs = qs.filter(date__gte=params["date_from"])
    if params.get("date_to") and "date" in names:
        qs = qs.filter(date__lte=params["date_to"])
    if params.get("ordering"):
        qs = qs.order_by(params["ordering"])
    return qs


# ------------------------------------------------------------------------ viewsets
class ResourceViewSet(viewsets.ModelViewSet):
    resource = None

    def initial(self, request, *a, **kw):
        super().initial(request, *a, **kw)
        set_current_user(request.user)
        cfg = RESOURCES[self.resource]
        perm = {"list": "view", "retrieve": "view", "create": "add", "update": "change", "partial_update": "change",
                "destroy": "delete", "export": "view", "template": "view", "import_file": "add"}.get(self.action)
        if perm and not request.user.can(cfg["module"], perm):
            raise PermissionDenied("لا تملك صلاحية / Permission denied")
        if cfg.get("readonly_all") and perm in ("add", "change", "delete"):
            raise PermissionDenied("للقراءة فقط / Read only")

    def get_queryset(self):
        cfg = RESOURCES[self.resource]
        model = cfg["model"]
        fks = [f.name for f in model._meta.get_fields() if isinstance(f, djm.ForeignKey)]
        qs = model.objects.all().select_related(*fks)
        qs = scope_qs(qs, cfg, self.request.user)
        if self.action == "list" or self.action == "export":
            qs = apply_filters(qs, cfg, self.request.query_params)
        if not qs.ordered:
            qs = qs.order_by("-pk")
        return qs

    def get_serializer_class(self):
        return make_serializer(self.resource)

    def perform_destroy(self, inst):
        if getattr(inst, "status", "draft") not in ("draft", "cancelled", "active") and hasattr(inst, "no"):
            raise ValidationError({"detail": "لا يمكن حذف مستند مرحل / Cannot delete a processed document"})
        try:
            inst.delete()
        except djm.ProtectedError:
            raise ValidationError({"detail": "السجل مرتبط بسجلات أخرى ولا يمكن حذفه، يمكنك تعطيله / Record is in use; deactivate it instead"})

    @action(detail=True, methods=["post"], url_path=r"do/(?P<act>[a-z_]+)")
    def do(self, request, pk=None, act=None):
        cfg = RESOURCES[self.resource]
        spec = {a: p for a, p, _ in cfg.get("actions", [])}
        if act not in spec:
            raise ValidationError({"detail": "Unknown action"})
        if not request.user.can(cfg["module"], spec[act]):
            raise PermissionDenied("لا تملك صلاحية هذا الإجراء / Permission denied")
        obj = self.get_object()
        with transaction.atomic():
            res = s.ACTIONS[self.resource][act](obj, request.user, request.data or {})
        out = {"ok": True}
        if res is not None and res.__class__ is not obj.__class__ and hasattr(res, "pk"):
            out["created"] = {"resource": MODEL_TO_RES.get(res.__class__), "id": res.pk, "no": str(res)}
        obj.refresh_from_db()
        out["record"] = self.get_serializer(obj).data
        return Response(out)

    @action(detail=False, methods=["post"], url_path=r"run/(?P<act>[a-z_]+)")
    def run(self, request, act=None):
        cfg = RESOURCES[self.resource]
        spec = dict(cfg.get("collection_actions", []))
        if act not in spec or not request.user.can(cfg["module"], spec[act]):
            raise PermissionDenied("Permission denied")
        return Response(s.COLLECTION_ACTIONS[self.resource][act](request.user, request.data or {}))

    # ---- import / export
    def _columns(self):
        cfg = RESOURCES[self.resource]
        ro = set(cfg.get("readonly", [])) | {"id", "created_at", "created_by", "approved_by", "approved_at"}
        return [f for f in model_fields(cfg["model"], cfg.get("fields")) if f.name not in ro and f.editable and f.name != "password"]

    @action(detail=False, methods=["get"])
    def export(self, request):
        cfg = RESOURCES[self.resource]
        fields = [f for f in model_fields(cfg["model"], cfg.get("fields")) if f.name != "password"]
        lang = 0 if request.query_params.get("lang", "ar") == "ar" else 1
        rows = []
        for obj in self.get_queryset()[:20000]:
            row = []
            for f in fields:
                v = getattr(obj, f.name)
                if isinstance(f, djm.ForeignKey):
                    v = str(v) if v else ""
                elif f.choices:
                    v = dict(f.choices).get(v, v)
                elif isinstance(v, Decimal):
                    v = float(v)
                elif hasattr(v, "isoformat"):
                    v = v.isoformat()[:19] if not hasattr(v, "tzinfo") or v.tzinfo is None else timezone.localtime(v).strftime("%Y-%m-%d %H:%M")
                elif isinstance(v, (dict, list)):
                    v = json.dumps(v, ensure_ascii=False)
                row.append(v)
            rows.append(row)
        head = [field_label(f.name)[lang] for f in fields]
        return table_response(f"{self.resource}", head, rows, request.query_params.get("fmt", "xlsx"))

    @action(detail=False, methods=["get"])
    def template(self, request):
        from openpyxl import Workbook
        from openpyxl.comments import Comment
        from openpyxl.styles import Font, PatternFill
        cols = self._columns()
        wb = Workbook()
        ws = wb.active
        ws.title = "data"
        ws.sheet_view.rightToLeft = False
        for i, f in enumerate(cols, 1):
            c = ws.cell(row=1, column=i, value=f.name)
            c.font = Font(bold=True, color="FFFFFF")
            c.fill = PatternFill("solid", fgColor="11983C")
            c.comment = Comment(field_label(f.name)[0], "SAM")
            ws.column_dimensions[c.column_letter].width = 18
        help_ws = wb.create_sheet("help")
        help_ws.append(["field", "الحقل", "Field", "type", "required", "choices / reference"])
        for f in cols:
            meta = field_meta(f)
            extra = ", ".join(f"{v}={l}" for v, l in (f.choices or [])) or (f"code of {meta.get('ref')}" if meta["type"] == "fk" else "")
            help_ws.append([f.name, meta["label"][0], meta["label"][1], meta["type"], "yes" if meta["required"] else "", extra])
        buf = io.BytesIO()
        wb.save(buf)
        resp = HttpResponse(buf.getvalue(), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        resp["Content-Disposition"] = f'attachment; filename="{self.resource}_template.xlsx"'
        return resp

    @action(detail=False, methods=["post"], url_path="import", parser_classes=[MultiPartParser])
    def import_file(self, request):
        cfg = RESOURCES[self.resource]
        up = request.FILES.get("file")
        if not up:
            raise ValidationError({"detail": "No file"})
        rows = read_table(up)
        cols = {f.name: f for f in self._columns()}
        labels = {field_label(n)[0]: n for n in cols} | {field_label(n)[1].lower(): n for n in cols}
        model = cfg["model"]
        created = updated = 0
        errors = []
        key = next((k for k in ("code", "no", "lot_no", "username") if k in cols), None)
        for idx, raw in enumerate(rows, start=2):
            try:
                data = {}
                for h, v in raw.items():
                    n = h if h in cols else labels.get(str(h).strip().lower()) or labels.get(str(h).strip())
                    if not n or v in (None, ""):
                        continue
                    data[n] = coerce(cols[n], v)
                if not data:
                    continue
                with transaction.atomic():
                    obj = model.objects.filter(**{key: data[key]}).first() if key and data.get(key) else None
                    if obj:
                        for k, v in data.items():
                            setattr(obj, k, v)
                        obj.save()
                        updated += 1
                    else:
                        obj = model(**data)
                        obj.full_clean(exclude=[f.name for f in model._meta.fields if f.name not in data])
                        obj.save()
                        created += 1
            except Exception as e:  # noqa
                errors.append({"row": idx, "error": str(e)[:300]})
        return Response({"created": created, "updated": updated, "errors": errors[:100]})


def coerce(f, v):
    if isinstance(f, djm.ForeignKey):
        rm = f.related_model
        sv = str(v).strip()
        if sv.endswith(".0"):
            sv = sv[:-2]
        for lf in LOOKUP_FIELDS:
            if any(x.name == lf for x in rm._meta.fields):
                o = rm.objects.filter(**{lf: sv}).first()
                if o:
                    return o
        if sv.isdigit():
            o = rm.objects.filter(pk=int(sv)).first()
            if o:
                return o
        raise ValueError(f"{f.name}: '{sv}' not found")
    if f.choices:
        sv = str(v).strip()
        for val, lab in f.choices:
            if sv in (val, str(lab)):
                return val
        raise ValueError(f"{f.name}: invalid choice '{sv}'")
    t = ftype(f)
    if t == "bool":
        return str(v).strip().lower() in ("1", "true", "yes", "نعم", "y")
    if t == "decimal":
        try:
            return Decimal(str(v).replace(",", ""))
        except InvalidOperation:
            raise ValueError(f"{f.name}: invalid number")
    if t == "int":
        return int(float(v))
    if t in ("date", "datetime") and hasattr(v, "isoformat"):
        return v.date() if t == "date" and hasattr(v, "date") else v
    if t == "json":
        return json.loads(v) if isinstance(v, str) else v
    sv = str(v).strip()
    return sv[:-2] if t == "text" and sv.endswith(".0") and sv[:-2].isdigit() else sv


def read_table(up):
    name = up.name.lower()
    if name.endswith((".xlsx", ".xlsm")):
        from openpyxl import load_workbook
        wb = load_workbook(up, read_only=True, data_only=True)
        ws = wb["data"] if "data" in wb.sheetnames else wb.active
        it = ws.iter_rows(values_only=True)
        head = [str(h).strip() if h is not None else "" for h in next(it)]
        return [dict(zip(head, r)) for r in it if any(c not in (None, "") for c in r)]
    text = up.read().decode("utf-8-sig")
    return list(csv.DictReader(io.StringIO(text)))


def table_response(name, head, rows, fmt="xlsx"):
    stamp = timezone.localtime().strftime("%Y%m%d_%H%M")
    if fmt == "csv":
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(head)
        w.writerows(rows)
        resp = HttpResponse("\ufeff" + buf.getvalue(), content_type="text/csv; charset=utf-8")
        resp["Content-Disposition"] = f'attachment; filename="{name}_{stamp}.csv"'
        return resp
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    wb = Workbook()
    ws = wb.active
    ws.sheet_view.rightToLeft = True
    ws.append(head)
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="11983C")
    for r in rows:
        ws.append(r)
    for col in ws.columns:
        ws.column_dimensions[col[0].column_letter].width = 18
    buf = io.BytesIO()
    wb.save(buf)
    resp = HttpResponse(buf.getvalue(), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    resp["Content-Disposition"] = f'attachment; filename="{name}_{stamp}.xlsx"'
    return resp


def build_viewsets():
    return {name: type(f"{name}ViewSet", (ResourceViewSet,), {"resource": name}) for name in RESOURCES}


# ------------------------------------------------------------------- plain endpoints
@api_view(["POST"])
@permission_classes([AllowAny])
def login(request):
    u = authenticate(username=request.data.get("username"), password=request.data.get("password"))
    if not u or not u.is_active:
        return Response({"detail": "اسم المستخدم أو كلمة المرور غير صحيحة / Invalid credentials"}, status=400)
    tok, _ = Token.objects.get_or_create(user=u)
    return Response({"token": tok.key})


@api_view(["POST"])
def logout(request):
    Token.objects.filter(user=request.user).delete()
    return Response({"ok": True})


@api_view(["GET"])
def schema(request):
    u = request.user
    menu = []
    for key, ar, en, items in MENU:
        vis = [r for r in items if u.can(RESOURCES[r]["module"], "view")]
        if vis:
            menu.append({"key": key, "label": [ar, en], "items": [{"name": r, "label": RESOURCES[r]["label"]} for r in vis]})
    company = m.Company.objects.first()
    from .reports import REPORTS
    return Response({
        "user": {"id": u.id, "username": u.username, "name": str(u), "role": u.role.code if u.role else ("admin" if u.is_superuser else ""),
                 "role_name": u.role.name if u.role else "مدير النظام", "branch": u.branch_id, "branch_name": str(u.branch or ""),
                 "van": u.van_id, "language": u.language, "superuser": u.is_superuser,
                 "perms": {k: user_perms(u, k) for k in MODULES}},
        "company": {"name": company.name, "name_en": company.name_en, "vat_no": company.vat_no, "address": company.address,
                    "phone": company.phone, "cr_no": company.cr_no} if company else {},
        "menu": menu, "modules": MODULES, "statuses": STATUSES,
        "resources": {r: resource_schema(r, u) for r in RESOURCES if u.can(RESOURCES[r]["module"], "view")},
        "reports": [{"key": k, "label": v["label"], "module": v.get("module", "reports")} for k, v in REPORTS.items()
                    if u.can(v.get("module", "reports"), "view") or u.can("reports", "view")],
    })


@api_view(["GET"])
def global_search(request):
    term = request.query_params.get("q", "").strip()
    out = []
    if len(term) < 2:
        return Response(out)
    for name, cfg in RESOURCES.items():
        if not request.user.can(cfg["module"], "view") or cfg.get("readonly_all"):
            continue
        qs = scope_qs(cfg["model"].objects.all(), cfg, request.user)
        q = Q()
        for f in cfg["search"]:
            q |= Q(**{f + "__icontains": term})
        hits = list(qs.filter(q)[:5])
        if hits:
            out.append({"resource": name, "label": cfg["label"], "hits": [{"id": h.pk, "text": str(h)} for h in hits]})
    return Response(out)


@api_view(["GET"])
def lookup(request, res):
    """Lightweight options for FK selects."""
    cfg = RESOURCES.get(res)
    if not cfg:
        return Response([])
    qs = scope_qs(cfg["model"].objects.all(), cfg, request.user)
    qs = apply_filters(qs, cfg, request.query_params)
    if "active" in [f.name for f in cfg["model"]._meta.fields] and not request.query_params.get("all"):
        qs = qs.filter(active=True)
    return Response([{"id": o.pk, "text": str(o)} for o in qs[:50]])


@api_view(["GET"])
def item_info(request):
    """Price/stock helper for invoice and van screens."""
    item = m.Item.objects.get(pk=request.query_params["item"])
    cust = m.Customer.objects.filter(pk=request.query_params.get("customer") or 0).first()
    wh = m.Warehouse.objects.filter(pk=request.query_params.get("warehouse") or 0).first()
    return Response({"price": s.price_for(cust, item) if cust else item.sale_price, "vat_rate": item.vat_rate,
                     "min_price": item.min_price, "available": s.balance(item, wh, approved_only=True) if wh else None,
                     "discount_pct": cust.discount_pct if cust else 0, "avg_cost": item.avg_cost})


@api_view(["GET"])
def van_stock(request):
    wid = request.query_params.get("warehouse") or request.user.van_id
    wh = m.Warehouse.objects.filter(pk=wid).first()
    if not wh:
        return Response({"warehouse": None, "items": []})
    rows = (m.StockMove.objects.filter(warehouse=wh).filter(Q(lot__isnull=True) | Q(lot__status="approved"))
            .values("item", "item__code", "item__name", "item__sale_price", "item__vat_rate", "item__pack_size_l")
            .annotate(q=Sum("qty")).filter(q__gt=0).order_by("item__code"))
    return Response({"warehouse": {"id": wh.id, "name": str(wh)}, "items": [
        {"id": r["item"], "code": r["item__code"], "name": r["item__name"], "price": r["item__sale_price"],
         "vat_rate": r["item__vat_rate"], "pack": r["item__pack_size_l"], "qty": r["q"]} for r in rows]})


@api_view(["POST"])
def van_sale(request):
    """One-shot van sale: creates and posts an invoice from the salesman's van."""
    u = request.user
    if not u.can("sales", "add"):
        raise PermissionDenied()
    set_current_user(u)
    d = request.data
    wh = m.Warehouse.objects.get(pk=d.get("warehouse") or u.van_id)
    cust = m.Customer.objects.get(pk=d["customer"])
    with transaction.atomic():
        inv = m.SalesInvoice.objects.create(customer=cust, warehouse=wh, branch=wh.branch, salesman=wh.salesman or u,
                                            payment_type=d.get("payment_type", "cash"), note=d.get("note", ""))
        for ln in d.get("lines", []):
            item = m.Item.objects.get(pk=ln["item"])
            m.SalesInvoiceLine.objects.create(doc=inv, item=item, qty=Decimal(str(ln["qty"])),
                                              unit_price=Decimal(str(ln.get("price") or s.price_for(cust, item))),
                                              discount_pct=Decimal(str(ln.get("discount_pct") or cust.discount_pct or 0)),
                                              vat_rate=item.vat_rate)
        s.invoice_post(inv, u, {})
        if d.get("collected") and inv.payment_type == "credit":
            r = m.CustomerReceipt.objects.create(customer=cust, salesman=inv.salesman, branch=inv.branch, amount=Decimal(str(d["collected"])))
            s.receipt_post(r, u, {})
    return Response({"id": inv.id, "no": inv.no, "total": inv.total})


@api_view(["GET"])
def print_doc(request, res, pk):
    cfg = RESOURCES[res]
    if not request.user.can(cfg["module"], "view"):
        raise PermissionDenied()
    obj = scope_qs(cfg["model"].objects.all(), cfg, request.user).get(pk=pk)
    data = make_serializer(res)(obj).data
    extra = {}
    if res == "salesinvoices" and obj.qr:
        import qrcode
        import base64
        img = qrcode.make(obj.qr)
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        extra["qr_png"] = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()
        extra["customer"] = {"name": obj.customer.name, "vat_no": obj.customer.vat_no, "address": obj.customer.address, "phone": obj.customer.phone}
    return Response({"record": data, **extra})


# --------------------------------------------------------------------- backup/restore
def _admin(request):
    if not (request.user.is_superuser or (request.user.role and request.user.role.code == "admin")):
        raise PermissionDenied("Admins only")


@api_view(["GET"])
def backup(request):
    _admin(request)
    buf = io.StringIO()
    management.call_command("dumpdata", "erp", "authtoken", "--natural-foreign", "--indent", "0", stdout=buf)
    resp = HttpResponse(buf.getvalue(), content_type="application/json")
    resp["Content-Disposition"] = f'attachment; filename="sam_backup_{timezone.localtime():%Y%m%d_%H%M}.json"'
    return resp


@api_view(["POST"])
@parser_classes([MultiPartParser])
def restore(request):
    _admin(request)
    up = request.FILES.get("file")
    if not up:
        raise ValidationError({"detail": "No file"})
    import tempfile, os
    with tempfile.NamedTemporaryFile("wb", suffix=".json", delete=False) as tmp:
        for chunk in up.chunks():
            tmp.write(chunk)
        path = tmp.name
    try:
        json.load(open(path, encoding="utf-8"))
        with transaction.atomic():
            management.call_command("flush", "--noinput")
            management.call_command("loaddata", path)
    finally:
        os.unlink(path)
    return Response({"ok": True})
