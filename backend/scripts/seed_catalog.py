"""Idempotently seed the public four-level service taxonomy.

Only inserts missing records. Existing categories, professions and services are
never overwritten, so this is safe to rerun against production.
Run from backend/: python -m scripts.seed_catalog
"""
from sqlalchemy import select

from app.db import SessionLocal
from app.models import Category, CatalogService, Profession

# parent slug -> (title, [(child slug, child title), ...])
CATALOG = {
    "home-repair": ("تعمیرات و نگهداری منزل", [
        ("plumbing", "لوله‌کشی و رفع نشتی"), ("electrical", "برق‌کاری ساختمان"),
        ("appliance-repair", "تعمیر لوازم خانگی"), ("cooling-heating", "سرویس کولر و پکیج"),
        ("carpentry", "نجاری و کابینت"), ("painting", "نقاشی ساختمان"),
    ]),
    "cleaning": ("نظافت و شست‌وشو", [
        ("home-cleaning", "نظافت منزل"), ("sofa-cleaning", "مبل‌شویی"),
        ("carpet-cleaning", "قالیشویی"), ("window-cleaning", "شیشه‌شویی"),
    ]),
    "construction": ("ساختمان و بازسازی", [
        ("tiling", "کاشی و سرامیک"), ("plastering", "گچ‌کاری"),
        ("renovation", "بازسازی"), ("insulation", "عایق‌کاری"),
    ]),
    "moving": ("حمل‌ونقل و اسباب‌کشی", [
        ("moving-home", "اسباب‌کشی منزل"), ("freight", "حمل بار"),
        ("packing", "بسته‌بندی اثاثیه"),
    ]),
    "technology": ("دیجیتال و فناوری", [
        ("phone-repair", "تعمیر موبایل"), ("computer-repair", "تعمیر لپ‌تاپ و رایانه"),
        ("web-design", "طراحی سایت"), ("network", "شبکه و دوربین"),
    ]),
    "education": ("آموزش", [
        ("language", "آموزش زبان"), ("math", "تدریس ریاضی"),
        ("music", "آموزش موسیقی"), ("programming", "آموزش برنامه‌نویسی"),
    ]),
    "beauty-lifestyle": ("زیبایی و سبک زندگی", [
        ("hair", "آرایش و پیرایش"), ("skin-care", "مراقبت پوست"),
        ("fitness", "مربی خصوصی ورزش"),
    ]),
    "automotive": ("خدمات خودرو", [
        ("mechanic", "مکانیکی سیار"), ("battery", "باتری خودرو"),
        ("car-wash", "کارواش در محل"),
    ]),
    "garden-pets": ("فضای سبز و حیوانات", [
        ("gardening", "باغبانی و هرس"), ("pet-care", "نگهداری حیوانات خانگی"),
    ]),
    "events": ("مراسم و رویداد", [
        ("photography", "عکاسی مراسم"), ("catering", "پذیرایی مراسم"),
        ("videography", "فیلم‌برداری"),
    ]),
}

# child slug -> (profession slug, profession title, [(service slug, service title), ...])
PROFESSION_CATALOG = {
    "plumbing": ("building-plumber", "لوله‌کش ساختمان", [("leak-repair", "رفع نشتی لوله"), ("faucet-installation", "نصب و تعویض شیرآلات"), ("pipe-installation", "لوله‌کشی و اصلاح مسیر لوله")]),
    "electrical": ("building-electrician", "برق‌کار ساختمان", [("electrical-fault", "عیب‌یابی و رفع اتصالی"), ("lighting-installation", "نصب روشنایی و لوستر"), ("wiring", "سیم‌کشی ساختمان")]),
    "appliance-repair": ("appliance-technician", "تعمیرکار لوازم خانگی", [("washing-machine-repair", "تعمیر ماشین لباسشویی"), ("refrigerator-repair", "تعمیر یخچال"), ("dishwasher-repair", "تعمیر ماشین ظرفشویی")]),
    "cooling-heating": ("hvac-technician", "تکنسین تأسیسات سرمایش و گرمایش", [("ac-service", "سرویس کولر گازی"), ("package-service", "سرویس و تعمیر پکیج"), ("radiator-repair", "هواگیری و تعمیر رادیاتور")]),
    "carpentry": ("carpenter-cabinetmaker", "نجار و کابینت‌ساز", [("cabinet-installation", "نصب کابینت"), ("door-repair", "تعمیر در و کمد"), ("woodwork", "ساخت و تعمیر مصنوعات چوبی")]),
    "painting": ("building-painter", "نقاش ساختمان", [("interior-painting", "نقاشی داخلی ساختمان"), ("wallpaper-installation", "نصب کاغذ دیواری"), ("wall-repair", "ترمیم و زیرسازی دیوار")]),
    "home-cleaning": ("home-cleaner", "نیروی نظافت منزل", [("routine-cleaning", "نظافت دوره‌ای منزل"), ("deep-cleaning", "نظافت عمیق و خانه‌تکانی")]),
    "sofa-cleaning": ("upholstery-cleaner", "متخصص مبل‌شویی", [("sofa-washing", "شست‌وشوی مبل در محل"), ("mattress-washing", "شست‌وشوی تشک و خوشخواب")]),
    "carpet-cleaning": ("carpet-cleaner", "متخصص قالیشویی", [("carpet-washing", "شست‌وشوی فرش و قالی"), ("rug-repair", "رفو و ترمیم فرش")]),
    "window-cleaning": ("window-cleaner", "شیشه‌شوی ساختمان", [("window-washing", "شست‌وشوی شیشه و پنجره"), ("facade-washing", "نظافت نمای شیشه‌ای")]),
    "tiling": ("tiler", "کاشی‌کار و سرامیک‌کار", [("tile-installation", "نصب کاشی و سرامیک"), ("grout-repair", "بندکشی و ترمیم کاشی")]),
    "plastering": ("plasterer", "گچ‌کار ساختمان", [("plastering-work", "گچ‌کاری دیوار و سقف"), ("plaster-repair", "ترمیم گچ و ترک دیوار")]),
    "renovation": ("renovation-contractor", "مجری بازسازی ساختمان", [("kitchen-renovation", "بازسازی آشپزخانه"), ("bathroom-renovation", "بازسازی سرویس بهداشتی"), ("full-renovation", "بازسازی کامل واحد")]),
    "insulation": ("insulation-specialist", "متخصص عایق‌کاری", [("roof-waterproofing", "عایق‌کاری و آب‌بندی پشت‌بام"), ("bathroom-waterproofing", "آب‌بندی سرویس و حمام")]),
    "moving-home": ("mover", "کارگر و متخصص اسباب‌کشی", [("home-moving", "اسباب‌کشی منزل"), ("furniture-moving", "جابجایی وسایل سنگین")]),
    "freight": ("local-driver", "راننده وانت و کامیونت", [("city-freight", "حمل بار درون‌شهری"), ("intercity-freight", "حمل بار بین‌شهری")]),
    "packing": ("packing-specialist", "متخصص بسته‌بندی اثاثیه", [("kitchen-packing", "بسته‌بندی ظروف و آشپزخانه"), ("furniture-packing", "بسته‌بندی مبلمان و لوازم")]),
    "phone-repair": ("mobile-repairer", "تعمیرکار موبایل", [("screen-replacement", "تعویض ال‌سی‌دی و صفحه‌نمایش"), ("battery-replacement", "تعویض باتری موبایل"), ("mobile-software", "رفع مشکلات نرم‌افزاری موبایل")]),
    "computer-repair": ("computer-technician", "تعمیرکار لپ‌تاپ و رایانه", [("laptop-hardware", "تعمیر سخت‌افزار لپ‌تاپ"), ("os-installation", "نصب سیستم‌عامل و نرم‌افزار"), ("computer-upgrade", "ارتقا حافظه و قطعات")]),
    "web-design": ("web-designer", "طراح و توسعه‌دهنده وب", [("business-website", "طراحی وب‌سایت شرکتی"), ("online-store", "طراحی فروشگاه اینترنتی"), ("website-support", "پشتیبانی و به‌روزرسانی سایت")]),
    "network": ("network-technician", "تکنسین شبکه و دوربین", [("cctv-installation", "نصب دوربین مداربسته"), ("network-cabling", "کابل‌کشی و راه‌اندازی شبکه"), ("router-setup", "راه‌اندازی مودم و روتر")]),
    "language": ("language-tutor", "مدرس زبان", [("conversation-class", "کلاس مکالمه زبان"), ("language-grammar", "آموزش گرامر و زبان عمومی")]),
    "math": ("math-tutor", "معلم خصوصی ریاضی", [("school-math", "تدریس ریاضی مدرسه"), ("university-math", "تدریس ریاضی دانشگاه")]),
    "music": ("music-teacher", "مدرس موسیقی", [("piano-lessons", "آموزش پیانو"), ("guitar-lessons", "آموزش گیتار"), ("music-theory", "آموزش تئوری موسیقی")]),
    "programming": ("programming-tutor", "مدرس برنامه‌نویسی", [("python-lessons", "آموزش پایتون"), ("javascript-lessons", "آموزش جاوااسکریپت"), ("web-development-lessons", "آموزش توسعه وب")]),
    "hair": ("hair-stylist", "آرایشگر و پیرایشگر", [("haircut", "کوتاهی و اصلاح مو"), ("hair-color", "رنگ و مش مو")]),
    "skin-care": ("skin-care-specialist", "متخصص خدمات مراقبت پوست", [("facial-cleaning", "پاکسازی و فیشیال پوست"), ("skin-care-session", "جلسه مراقبت و آبرسانی پوست")]),
    "fitness": ("fitness-coach", "مربی خصوصی ورزش", [("personal-training", "تمرین خصوصی ورزشی"), ("fitness-plan", "طراحی برنامه تمرینی")]),
    "mechanic": ("mobile-mechanic", "مکانیک سیار خودرو", [("car-diagnostics", "عیب‌یابی خودرو"), ("oil-change", "تعویض روغن و فیلتر"), ("brake-service", "سرویس ترمز خودرو")]),
    "battery": ("car-battery-specialist", "متخصص باتری خودرو", [("battery-test", "تست باتری و دینام"), ("battery-replacement-service", "تعویض باتری خودرو در محل")]),
    "car-wash": ("mobile-car-wash", "کارواش سیار", [("exterior-car-wash", "شست‌وشوی بدنه خودرو"), ("interior-car-cleaning", "نظافت داخل خودرو")]),
    "gardening": ("gardener", "باغبان", [("tree-pruning", "هرس درخت و درختچه"), ("planting", "کاشت گل و گیاه"), ("garden-maintenance", "نگهداری فضای سبز")]),
    "pet-care": ("pet-sitter", "نگهدار حیوانات خانگی", [("pet-sitting", "نگهداری روزانه حیوان خانگی"), ("dog-walking", "پیاده‌روی و مراقبت از سگ")]),
    "photography": ("event-photographer", "عکاس مراسم", [("event-photography", "عکاسی جشن و مراسم"), ("portrait-photography", "عکاسی پرتره")]),
    "catering": ("event-caterer", "مجری پذیرایی مراسم", [("party-catering", "پذیرایی مهمانی و مراسم"), ("food-service", "تهیه و سرو غذا برای مراسم")]),
    "videography": ("event-videographer", "فیلم‌بردار مراسم", [("event-videography", "فیلم‌برداری جشن و مراسم"), ("video-editing", "تدوین و مونتاژ فیلم مراسم")]),
}


def get_or_create_category(db, slug, title, parent_id=None, sort_order=0):
    item = db.scalar(select(Category).where(Category.slug == slug))
    if item is None:
        item = Category(slug=slug, title=title, parent_id=parent_id, sort_order=sort_order, is_active=True)
        db.add(item)
        db.flush()
    return item


def main():
    seeded_categories = seeded_professions = seeded_services = 0
    with SessionLocal() as db:
        for parent_order, (parent_slug, (parent_title, children)) in enumerate(CATALOG.items()):
            parent = get_or_create_category(db, parent_slug, parent_title, sort_order=parent_order)
            seeded_categories += 1
            for child_order, (child_slug, child_title) in enumerate(children):
                child = get_or_create_category(
                    db, f"{parent_slug}-{child_slug}", child_title,
                    parent_id=parent.id, sort_order=child_order,
                )
                seeded_categories += 1
                definition = PROFESSION_CATALOG.get(child_slug)
                if definition is None:
                    continue
                profession_slug, profession_title, services = definition
                profession = db.scalar(select(Profession).where(Profession.slug == profession_slug))
                if profession is None:
                    profession = Profession(
                        category_id=child.id, slug=profession_slug, title=profession_title,
                        sort_order=0, is_active=True,
                    )
                    db.add(profession)
                    db.flush()
                    seeded_professions += 1
                for service_order, (service_slug, service_title) in enumerate(services):
                    catalog_slug = f"{profession_slug}-{service_slug}"
                    service = db.scalar(select(CatalogService).where(CatalogService.slug == catalog_slug))
                    if service is None:
                        db.add(CatalogService(
                            profession_id=profession.id, slug=catalog_slug, title=service_title,
                            sort_order=service_order, is_active=True,
                        ))
                        seeded_services += 1
        db.commit()
    print(
        f"Forsat taxonomy seeded: {seeded_categories} category levels checked, "
        f"{seeded_professions} professions inserted, {seeded_services} catalog services inserted."
    )

    # The production deployment already runs this idempotent seed after migrations.
    # Add clearly labelled demo specialists without creating fake customers or orders.
    from scripts.seed_demo import seed_demo_providers
    seed_demo_providers()


if __name__ == "__main__":
    main()
