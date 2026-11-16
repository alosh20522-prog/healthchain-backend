"""Idempotently seed public Sana'a hospital directory records into PostgreSQL.

Run from the repository root with:
    .\\venv\\Scripts\\python.exe scripts/seed_sanaa_hospitals.py

Phone/address values are transcribed from the public source URLs below. Review
them with each facility before using this curated seed in a production directory.
"""

import asyncio
import sys
from pathlib import Path

from sqlalchemy import select

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.database import SessionLocal
from app.models import Facility


HOSPITALS = [
    {
        "name": "مستشفى جامعة العلوم والتكنولوجيا",
        "address": "اليمن، صنعاء، شارع الستين الغربي",
        "phone": "+967-1-500000",
        "source": "https://usthyemen.com.ye/contact-us",
    },
    {
        "name": "المستشفى الأهلي الحديث",
        "address": "اليمن، صنعاء، شارع الستين الجنوبي، مقابل فج عطان",
        "phone": "+967-1-444484",
        "source": "https://healthnewsye.com/hospitals/المستشفى-الأهلي-الحديث-تعرف-عليه/",
    },
    {
        "name": "المستشفى الأوروبي الحديث",
        "address": "اليمن، صنعاء، شارع الستين الغربي",
        "phone": "+967-1-577777",
        "source": "https://mehyemen.com/",
    },
    {
        "name": "المستشفى الألماني الحديث",
        "address": "اليمن، صنعاء، شارع تعز، بالقرب من تقاطع شارع الستين",
        "phone": "+967-1-600000",
        "source": "https://sanaamedical.net/950/",
    },
    {
        "name": "مستشفى الخمسين",
        "address": "اليمن، صنعاء، شارع الخمسين، بعد جولة بيت بوس",
        "phone": "+967-1-680552",
        "source": "https://sanaamedical.net/2182/مستشفى-الخمسين",
    },
    {
        "name": "المستشفى الملكي",
        "address": "اليمن، صنعاء، شارع الخمسين، جولة بيت بوس، أمام الظياني للسيراميك",
        "phone": "+967-1-687000",
        "source": "https://sanaamedical.net/666/المستشفى-الملكي",
    },
    {
        "name": "مستشفى السبعين للأمومة والطفولة",
        "address": "اليمن، صنعاء، ميدان السبعين، بجوار جامع الشعب",
        "phone": "+967-1-262218",
        "source": "https://sanaamedical.net/1999/مستشفى-السبعين-للأمومة-والطفولة",
    },
    {
        "name": "هيئة المستشفى الجمهوري التعليمي",
        "address": "اليمن، صنعاء، شارع الزبيري",
        "phone": "+967-1-274285",
        "source": "https://sanaamedical.net/1345/",
    },
    {
        "name": "مستشفى أزال",
        "address": "اليمن، صنعاء، شارع الستين الشمالي، نهاية جسر مذبح",
        "phone": "+967-771770772",
        "source": "https://daleelcom.net/ar/business_directory/detials/4665",
    },
    {
        "name": "المستشفى اليمني هلث الدولي",
        "address": "اليمن، صنعاء، شارع تعز، حزيز، بعد نادي الفروسية",
        "phone": "+967-1-694446",
        "source": "https://sanaamedical.net/2168/المستشفى-اليمني-هلث-الدولي",
    },
]


async def seed() -> None:
    created = 0
    updated = 0
    async with SessionLocal() as session:
        for item in HOSPITALS:
            facility = await session.scalar(
                select(Facility).where(
                    Facility.name == item["name"],
                    Facility.address == item["address"],
                )
            )
            if facility is None:
                facility = Facility(
                    name=item["name"],
                    address=item["address"],
                    phone=item["phone"],
                    type="hospital",
                    approval_status="approved",
                )
                session.add(facility)
                created += 1
            else:
                facility.phone = item["phone"]
                facility.type = "hospital"
                facility.approval_status = "approved"
                updated += 1
        await session.commit()
    print(f"تم تجهيز {len(HOSPITALS)} مستشفيات: أضيف {created}، وتم تحديث {updated}.")


if __name__ == "__main__":
    asyncio.run(seed())
