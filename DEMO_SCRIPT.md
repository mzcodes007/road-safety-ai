# Road Safety AI v2: Final Evaluation Script (about 11 minutes)

**Teen bolne wale, time barabar baanta hai (har ek ka ~3.5 min):**
- **Ishika**: problem, Driver demo (simple parts), closing
- **Mukund**: "hardcoded nahi hai" ka proof (danger points + physics), driver-behaviour AI, Model Lab
- **Khushi**: Any place (real roads), Authority tab (black spots, Shapley, fixes, budget), Analytics

> **Demo se pehle (5 min pehle):** `venv\Scripts\activate` → `python app.py` → browser mein http://127.0.0.1:5000.
> Top bar mein **Hour = 23**, **Weather = Heavy rain**, **Weekend ✔** set karke rakho. Volume ON (voice alerts ke liye).
> Internet na ho to bhi chalega: sirf live weather aur Any place band honge, baaki sab offline hai.

---

## 1. ISHIKA: Problem aur solution (0:00 to 1:30)

**Bolna:**
"Good morning sir. Humara project hai **Road Safety AI**. India mein MoRTH ki 2022 report ke hisaab se ek saal mein lagbhag 4.6 lakh road accidents hue aur 1.68 lakh logon ki maut hui. Matlab har ghante karib 19 log.

Zyaadatar accidents kuch hi jagahon par baar-baar hote hain, jinhe **black spots** kehte hain. Jaise college ke paas ek tight mod ho jahan raat ko light nahi hai: wahan baar-baar accident hota hai.

Humara system teen logon ki madad karta hai:
1. **Driver**: khatarnak jagah aane se *pehle* voice alert, English aur Hindi mein, aur ek safer route.
2. **Traffic authority**: kaunsi sadak sabse khatarnak hai, kyun hai, aur limited budget mein kya fix karein.
3. **Analyst / examiner**: poora model evaluation, Model Lab tab mein.

Ek baat hum pehle hi saaf bata dein: road-risk model **synthetic data** par trained hai, kyunki India ka crash-level data (iRAD) public nahi hai. Ye app mein bhi har jagah likha hai."

---

## 2. ISHIKA: Driver demo (1:30 to 3:30)

**Click:** Driver tab. Live weather card dikhao.

**Bolna:** "Ye Greater Noida ka **live weather** hai, Open-Meteo se aata hai. AI isko input ki tarah use karta hai."

**Click:** Route planner mein **Pari Chowk → Bennett University** pehle se selected hai. **Plan** dabao.

**Bolna:** "Do route milte hain: **Fastest** aur **Safest**. Safest route thoda lamba hai, par usme high-risk stretches kam hain. Jaise Google Maps sabse tez rasta batata hai, hum sabse *surakshit* rasta bhi batate hain."

**Click:** Safest card select karo. Map par **red ⚠ danger points** dikhao.

**Bolna:** "Ye laal number wale nishaan **danger points** hain. Gaadi sirf in jagahon se pehle hi bolegi, baaki raste mein chup rahegi."

**Click:** Demo speed 10×, **▶ Start**. Gaadi chalegi, uska muh raste ki direction mein hoga.

**Bolna (jab voice bole):** "Suniye, danger point se kuch sau meter pehle alert aaya, aur saath mein reason bhi bataya: jaise sharp curve ya poor lighting."

**Click:** **हिं** button dabao. Agle danger point par Hindi voice aayegi.

**Bolna:** "Hindi mein bhi, taaki truck driver ya koi bhi aam aadmi samajh sake."

---

## 3. MUKUND: "Ye hardcoded nahi hai": danger points + physics (3:30 to 5:30)

**Bolna:**
"Sir, pichli baar lag sakta tha ki alerts hardcoded hain, isliye ab hum dikhate hain ki voice **kab aur kyun** bolti hai.

1. Har road stretch ke liye model ek **probability of accident** deta hai, abhi ke hour, weather, weekend ke hisaab se.
2. Jo stretch **HIGH** band mein hai, wahi **danger point** banta hai (laal ⚠). Voice sirf wahan bolti hai. Medium stretch par sirf screen par caution aata hai, voice nahi."

**Click (proof):** Gaadi Reset karo. Top bar mein **Hour = 13, Weather = Clear** karo.

**Bolna:** "Dekhiye, dopahar ke saaf mausam mein isi raste par **0 danger points** hain. Ab..."

**Click:** **Hour = 23, Weather = Heavy rain** wapas karo.

**Bolna:** "...raat aur baarish mein danger points wapas aa gaye. Raasta wahi hai, sirf conditions badli. Agar hardcoded hota to ye nahi badalta."

**Bolna (physics):**
"Alert *kitni door* pehle aaye, ye bhi fixed nahi hai, physics se nikalta hai:
**Stopping distance = reaction distance + v² / (2·μ·g)**.
Baarish mein sadak ka friction μ kam hota hai (0.70 se 0.35), isliye stopping distance badhti hai aur alert aur pehle aata hai. Neeche **stopping distance** aur **look-ahead** ke numbers live dikh rahe hain: speed badhao, ye badhte hain."

**Click:** Driver state **😴 Drowsy** dabao, gaadi Start karo.

**Bolna:** "Driver-behaviour AI 9 sensor features dekhta hai: PERCLOS (aankh kitni der band), yawns, lane deviation, harsh braking. Ye sensors abhi **simulated** hain. Drowsy hone par ek baar warning aati hai, aur agar drowsy driver HIGH danger point par pahunche to alert **CRITICAL** ho jaata hai. Ise **alert fusion** kehte hain."

---

## 4. MUKUND: Model Lab (5:30 to 7:00)

**Click:** 🧠 Model Lab tab.

**Bolna:**
"Humne 5 models compare kiye: Logistic Regression baseline, Random Forest, Extra Trees, Hist Gradient Boosting aur Neural Net.

- **Temporal split**: 2021-22 par train, 2023 par validate, 2024 par test. Future ka data training mein nahi gaya, jaise asli zindagi mein hota hai.
- Winner: **Hist Gradient Boosting**. 2024 test par ROC-AUC **0.912**, PR-AUC **0.689** (Logistic baseline 0.675), recall **84%**, precision **43%**.
- Accidents rare hain (13%), isliye humne accuracy nahi, **PR-AUC** se model chuna.
- Threshold aisa rakha ki 85% dangerous cases pakde jaayein, kyunki ek khatarnak sadak miss karna ek extra alarm se zyada mehenga hai.
- **Isotonic calibration**: model agar 30% bole to sach mein lagbhag 30% hi ho. Calibration chart ye dikhata hai."

---

## 5. KHUSHI: Any place: asli sadkein (7:00 to 8:00)

**Click:** Driver tab → **🌍 Any place (real roads)** → **Plan on real roads**.

**Bolna:**
"Demo network ke alawa hum **kisi bhi asli jagah** ka route le sakte hain. OpenStreetMap se jagah dhoondhte hain, OSRM se asli road route aata hai. Har route ko ~500 metre ke tukdon mein kaata jaata hai, aur har tukde ka AI risk nikalta hai.

Imaandaari se: asli sadak par **curvature, junctions aur road class measure** hote hain; lighting, potholes aur crash history **estimate** hote hain. Ye bhi map tooltip par likha hai."
*(Internet na ho to: "Ye feature internet maangta hai, isliye demo network offline backup hai.")*

---

## 6. KHUSHI: Authority tab (8:00 to 10:00)

**Click:** 🏛️ Authority tab.

**Bolna:** "Ye traffic police ya NHAI ke liye hai. Black spots **expected harm** se rank hote hain, yaani accident ki probability × kitna gambhir hoga (minor, serious, fatal)."

**Click:** #1 black spot par **Explain**.

**Bolna:**
"Ye **Shapley values** hain, game theory se aaye hain. 12 factor groups ke saare 4,096 combinations try karke nikalta hai ki har factor ne risk kitna badhaya. Laal = risk badhaya, hara = ghataya. Matlab AI sirf ye nahi batata *kahan* khatra hai, ye bhi batata hai *kyun*. Neeche 24 ghante ka risk curve hai."

**Click:** Kisi fix par **Apply** (jaise LED lighting). Harm kam hota dikhao.

**Click:** Budget optimiser: **₹50 lakh → Optimise → Apply this plan**.

**Bolna:**
"Sarkar ke paas budget limited hota hai. Ye **0/1 knapsack** dynamic programming hai: ₹50 lakh mein kaunse fixes lagayein taaki poore network ka sabse zyada harm kam ho. Fix ki costs illustrative assumptions hain, asli quotes nahi."

---

## 7. KHUSHI: Analytics (10:00 to 10:30)

**Click:** 📊 Analytics tab. Phir map ke layer box mein **Hotspot clusters** on karo.

**Bolna:** "Purane crashes ke patterns: raat, weekend aur monsoon mein zyada accidents. Map par **DBSCAN clustering** se crash hotspots nikale hain. Ye data synthetic hai, upar label laga hai."

---

## 8. ISHIKA: Closing (10:30 to 11:00)

**Bolna:**
"Sir, summary: humara system **predict** karta hai (kahan aur kab khatra hai), **explain** karta hai (kyun), **alert** karta hai (driver ko, sahi waqt par), aur **plan** karta hai (authority ko, budget ke andar).

Limitations hum maante hain: road-risk model synthetic data par hai, driver sensors simulated hain, aur fix costs assumption hain.

Aage: iRAD jaisa asli Indian crash data, phone camera se asli drowsiness detection, aur MoRTH state tables se validation. Thank you!"

---

### Agar kuch atak jaaye (backup lines)
- **Voice nahi aayi:** "Browser ka speech engine hai, alert text upar banner aur Alert log mein dikh raha hai."
- **Internet gaya:** "Live weather aur Any place online features hain; core AI, routing aur alerts poore offline chalte hain."
- **Page atka:** browser refresh (F5). Server ko kuch nahi hota.
