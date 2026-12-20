# NutriFit AI — واجهة تجربة نموذج الأكل المصري

دي حزمة ويب جاهزة للتجربة: ترفع صورة أكلة، ويعرض الموقع اسمها بالعربي والإنجليزي، الارتباط بالمطبخ/الدولة، المكونات المعتادة، مسببات الحساسية المحتملة، ثقة النموذج، وأقرب 3 توقعات. تقدر تنزّل التقرير بصيغة JSON.

## الملف الذي يستخدمه الموقع بالضبط

**`models/nutrifit_motmaen_classifier.keras`**

ده ملف الـ checkpoint الفعلي الذي يحتوي أوزان ومعمارية الموديل. بقية الملفات ليست موديلات:

- `class_names.json`: ترتيب الفئات التسع؛ لازم يفضل مطابقًا لمخارج الموديل.
- `class_metadata.json`: أسماء الأكلات بالعربي والإنجليزي والمكونات والمطبخ.
- `model_manifest.json`: شكل الإدخال وتعريف الموديل.
- `evaluation_metrics.json`: مقاييس محفوظة من جلسة التدريب.
- `inference.py`: كود تحميل الموديل وتشغيل التنبؤ وتحويل الناتج إلى JSON.
- `app.py`: واجهة الويب لتجربة الصور.
- `api.py`: REST API لو فريق الـ Backend محتاج يستهلك الموديل.

**مهم:** لا ترفع ملف `.keras` وحده وتتوقع أن الويب يشتغل. ارفع مجلد المشروع كاملًا، مع الحفاظ على مجلد `models/` والملفات المرافقة.

## تشغيل محلي على جهازك

يفضل Python 3.11 لهذا الملف البيئي.

```bash
python -m venv .venv
```

Windows:
```bash
.venv\\Scripts\\activate
```

macOS / Linux:
```bash
source .venv/bin/activate
```

بعدها:
```bash
python -m pip install --upgrade pip
pip install -r requirements.txt
streamlit run app.py
```

افتح الرابط المحلي الذي يظهر في الطرفية، غالبًا `http://localhost:8501`.

## نشر الموقع على Streamlit Community Cloud

1. فك ضغط ملف ZIP.
2. ارفع **محتويات مجلد** `NutriFit_Motmaen_Web_Test` إلى Repository على GitHub، وليس ملف ZIP كما هو.
3. تأكد أن `app.py` و`requirements.txt` في جذر الـ Repository وأن مجلد `models/` موجود.
4. من Streamlit Community Cloud اختر Repository ثم Branch ثم Main file path = `app.py`.
5. من Advanced settings اختر Python 3.11.
6. Deploy.

الاستضافة تنشر الكود الموجود في GitHub وتحتاج ملفات الموديل وملفات الاعتماد أن تكون داخل المستودع أو متاحة للتطبيق. راجع توثيق Streamlit قبل نشر Repository خاص أو تغيير إعدادات الوصول.

## استخدام نفس الموديل من Backend آخر

```python
from inference import get_model_bundle, predict_image

bundle = get_model_bundle()  # loads models/nutrifit_motmaen_classifier.keras
report = predict_image("meal.jpg", bundle=bundle, top_k=3)
print(report["food"]["name_ar"])
print(report["recognition"]["confidence_percent"])
```

أو شغّل REST API:

```bash
uvicorn api:app --host 0.0.0.0 --port 8000
```

Endpoints:
- `GET /health`
- `GET /model-info`
- `POST /predict` مع multipart field اسمه `file`، واختياريًا `top_k` و`review_threshold`.
- Swagger docs: `/docs`.

Example:
```bash
curl -X POST "http://localhost:8000/predict?top_k=3" \
  -F "file=@meal.jpg"
```

## شكل النتيجة

يرجع التنبؤ JSON فيه:
- `recognition`: اسم الفئة التي خرجت من الموديل، الثقة، وحالة مراجعة الثقة وأفضل 3 توقعات.
- `food`: الاسم العربي والإنجليزي، الدولة/المطبخ المرتبط بالطبق، وملاحظة عن الأصل.
- `ingredients`: مكونات الوصفة المعتادة، المكونات الاختيارية، ومسببات الحساسية المحتملة.
- `nutrition`: قيم `null` حاليًا مع status يوضح أن حساب التغذية ينتظر وصفة موثقة وحجم حصة.

## حدود النموذج الحالية

1. الـ Checkpoint فيها **9 مخارج فقط** وبالترتيب الموجود في `class_names.json`: Fattah, Fool, Hawawshy, Koshari, Kunafa, Mahshy El Kosa, Ptata, Taameya, Umm Ali.
2. التصنيف مغلق على التسع فئات. صورة طبق غير موجود ضمن الفئات قد تحصل رغم ذلك على أحد التصنيفات التسعة؛ استخدم confidence كمؤشر للمراجعة وليس كاحتمال معاير.
3. `Ptata` هو الاسم الفعلي في Labels التدريب. عرضناه كـ Baked Sweet Potato حسب Metadata المرفقة، ويجب مراجعة صور الفئة الأصلية قبل الإطلاق العام.
4. المكونات المعروضة **مرجعية لوصفة معتادة** وليست مكونات اكتشفها الموديل بصريًا واحدًا واحدًا.
5. الدولة هي ارتباط الطبق بالمطبخ وليست بلد زراعة كل مكوّن.
6. السعرات والماكروز لا يتم حسابها من الصورة بهذا الـ Checkpoint. ستظل null إلى أن نربط وصفة ذات كميات مؤكدة ووزن الحصة.

## ملاحظة الأداء والتقييم

`evaluation_metrics.json` يحتوي القيم المحفوظة من التدريب السابق: 9 classes، 765 train، 160 validation، 135 test، test accuracy 88.89% وtest macro-F1 حوالي 0.889. الموقع يعرضها باعتبارها سجلًا من ملف التدريب، ولا يعيد احتسابها. لم يتم إجراء تدريب جديد ضمن حزمة النشر.
