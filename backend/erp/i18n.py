"""Arabic labels for fields, statuses and actions (English falls back to a prettified field name)."""

FIELDS = {
    "id": "الرقم", "code": "الرمز", "name": "الاسم", "name_en": "الاسم بالإنجليزية", "active": "نشط",
    "no": "رقم المستند", "date": "التاريخ", "status": "الحالة", "note": "ملاحظات", "created_by": "أنشئ بواسطة",
    "created_at": "تاريخ الإنشاء", "approved_by": "اعتمد بواسطة", "approved_at": "تاريخ الاعتماد",
    "subtotal": "الإجمالي قبل الخصم", "discount": "الخصم", "vat": "ضريبة القيمة المضافة", "total": "الإجمالي",
    "city": "المدينة", "is_factory": "مصنع", "phone": "الهاتف", "address": "العنوان", "email": "البريد الإلكتروني",
    "permissions": "الصلاحيات", "all_branches": "كل الفروع", "username": "اسم المستخدم", "full_name": "الاسم الكامل",
    "role": "الدور", "branch": "الفرع", "language": "اللغة", "van": "سيارة المندوب (مستودع)", "commission_pct": "نسبة العمولة %",
    "is_active": "مفعل", "password": "كلمة المرور", "kind": "النوع", "category": "الفئة", "unit": "الوحدة",
    "family": "عائلة المنتج", "viscosity_grade": "درجة اللزوجة", "api_spec": "مواصفة API", "pack_size_l": "حجم العبوة (لتر)",
    "units_per_carton": "عدد بالكرتون", "barcode": "الباركود", "std_cost": "التكلفة المعيارية", "avg_cost": "متوسط التكلفة",
    "sale_price": "سعر البيع", "min_price": "أقل سعر", "vat_rate": "نسبة الضريبة %", "reorder_level": "حد إعادة الطلب",
    "requires_qc": "يتطلب فحص جودة", "shelf_life_days": "مدة الصلاحية (يوم)", "capacity": "السعة (لتر)",
    "allowed_item": "المادة المسموحة", "salesman": "المندوب", "vehicle": "السيارة", "lot_no": "رقم الدفعة", "item": "الصنف",
    "supplier_lot": "دفعة المورد", "supplier": "المورد", "mfg_date": "تاريخ الإنتاج", "expiry_date": "تاريخ الانتهاء",
    "unit_cost": "تكلفة الوحدة", "production_order": "أمر الإنتاج", "warehouse": "المستودع", "lot": "الدفعة", "qty": "الكمية",
    "ref_type": "نوع المرجع", "ref_no": "المرجع", "user": "المستخدم", "from_warehouse": "من مستودع", "to_warehouse": "إلى مستودع",
    "sent_at": "تاريخ الإرسال", "received_at": "تاريخ الاستلام", "reason": "السبب", "system_qty": "كمية النظام",
    "counted_qty": "الكمية الفعلية", "vat_no": "الرقم الضريبي", "country": "الدولة", "payment_terms_days": "مدة السداد (يوم)",
    "approved": "معتمد", "required_date": "تاريخ الاحتياج", "requisition": "طلب الشراء", "expected_date": "تاريخ التوريد المتوقع",
    "unit_price": "سعر الوحدة", "received_qty": "الكمية المستلمة", "purchase_order": "أمر الشراء",
    "supplier_invoice_no": "رقم فاتورة المورد", "amount": "المبلغ", "method": "طريقة الدفع", "reference": "المرجع",
    "stage": "المرحلة", "result": "النتيجة", "appearance": "المظهر", "viscosity_40": "اللزوجة عند 40°", "viscosity_100": "اللزوجة عند 100°",
    "viscosity_index": "مؤشر اللزوجة", "flash_point": "نقطة الوميض", "pour_point": "نقطة الانسكاب", "density": "الكثافة",
    "tbn": "رقم القاعدية TBN", "water_ppm": "الماء (ppm)", "inspector": "الفاحص", "product": "المنتج", "revision": "المراجعة",
    "scrap_pct": "نسبة الهالك %", "bom": "قائمة المواد", "qty_planned": "الكمية المخططة", "qty_produced": "الكمية المنتجة",
    "qty_rejected": "الكمية المرفوضة", "blend_tank": "خزان الخلط", "fg_warehouse": "مستودع المنتج التام", "batch_no": "رقم التشغيلة",
    "material_cost": "تكلفة المواد", "packaging_cost": "تكلفة التعبئة", "conversion_cost": "تكلفة التشغيل", "total_cost": "التكلفة الكلية",
    "started_at": "بدأ في", "finished_at": "انتهى في", "planned_qty": "الكمية المخططة", "segment": "الشريحة", "cr_no": "السجل التجاري",
    "credit_limit": "الحد الائتماني", "discount_pct": "نسبة الخصم %", "customer": "العميل", "price": "السعر",
    "payment_type": "طريقة البيع", "paid": "المدفوع", "cost_total": "التكلفة", "uuid": "المعرف الفريد", "invoice_hash": "بصمة الفاتورة",
    "qr": "رمز QR", "invoice": "الفاتورة", "refund_method": "طريقة الاسترداد", "year": "السنة", "month": "الشهر",
    "target_amount": "المستهدف", "type": "النوع", "parent": "الحساب الأب", "is_group": "حساب تجميعي", "memo": "البيان",
    "source": "المصدر", "account": "الحساب", "debit": "مدين", "credit": "دائن", "paid_from": "مدفوع من حساب",
    "description": "الوصف", "department": "القسم", "job_title": "المسمى الوظيفي", "nationality": "الجنسية", "id_no": "رقم الهوية/الإقامة",
    "hire_date": "تاريخ التعيين", "basic_salary": "الراتب الأساسي", "housing": "بدل السكن", "transport": "بدل النقل",
    "other_allowance": "بدلات أخرى", "gosi_pct": "التأمينات %", "iban": "الآيبان", "employee": "الموظف", "check_in": "الحضور",
    "check_out": "الانصراف", "start_date": "من تاريخ", "end_date": "إلى تاريخ", "days": "الأيام", "basic": "الأساسي",
    "allowances": "البدلات", "overtime": "إضافي", "deductions": "الخصومات", "gosi": "التأمينات", "net": "الصافي",
    "serial_no": "الرقم التسلسلي", "purchase_date": "تاريخ الشراء", "cost": "التكلفة", "salvage_value": "القيمة التخريدية",
    "life_years": "العمر (سنوات)", "accumulated_dep": "مجمع الإهلاك", "plate_no": "رقم اللوحة", "model": "الموديل",
    "driver": "السائق", "asset": "الأصل", "odometer": "العداد", "insurance_expiry": "انتهاء التأمين",
    "registration_expiry": "انتهاء الاستمارة", "liters": "اللترات", "next_due": "الموعد القادم", "currency": "العملة",
    "default_vat": "الضريبة الافتراضية", "conversion_cost_per_liter": "تكلفة التشغيل لكل لتر", "at": "الوقت", "action": "الإجراء",
    "object_id": "رقم السجل", "object_repr": "السجل", "changes": "التغييرات", "balance": "الرصيد", "lines": "البنود",
}

STATUSES = {
    "draft": ("مسودة", "Draft"), "submitted": ("مرسل", "Submitted"), "approved": ("معتمد", "Approved"),
    "rejected": ("مرفوض", "Rejected"), "ordered": ("تم الطلب", "Ordered"), "partial": ("مستلم جزئياً", "Partially received"),
    "received": ("مستلم", "Received"), "cancelled": ("ملغي", "Cancelled"), "posted": ("مرحل", "Posted"),
    "sent": ("مرسل/بالطريق", "In transit"), "released": ("مطلق للإنتاج", "Released"), "blend_qc": ("فحص الخلطة", "Blend QC"),
    "blend_approved": ("خلطة معتمدة - جاهز للتعبئة", "Blend approved"), "final_qc": ("الفحص النهائي", "Final QC"),
    "done": ("مكتمل", "Done"), "hold": ("معلق", "On hold"), "obsolete": ("ملغاة", "Obsolete"),
    "pending": ("قيد الفحص", "Pending"), "quarantine": ("حجر", "Quarantine"),
}

ACTIONS = {
    "submit": ("إرسال للاعتماد", "Submit"), "approve": ("اعتماد", "Approve"), "reject": ("رفض", "Reject"),
    "create_po": ("إنشاء أمر شراء", "Create PO"), "create_grn": ("استلام البضاعة", "Receive goods"), "cancel": ("إلغاء", "Cancel"),
    "post": ("ترحيل", "Post"), "hold": ("تعليق", "Hold"), "release": ("إطلاق للإنتاج", "Release"),
    "blend": ("صرف المواد والخلط", "Issue & blend"), "fill": ("التعبئة والتغليف", "Fill & pack"),
    "send": ("إرسال", "Send"), "receive": ("استلام", "Receive"), "load": ("تحميل أرصدة النظام", "Load system qty"),
    "generate": ("توليد المسير", "Generate"), "close": ("إغلاق", "Close"), "depreciate": ("تشغيل الإهلاك الشهري", "Run monthly depreciation"),
}


def field_label(name, verbose=None):
    en = (verbose or name).replace("_", " ").strip()
    en = en[:1].upper() + en[1:]
    return FIELDS.get(name, en), en
