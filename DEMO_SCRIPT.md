# Road Safety AI v2: Final Evaluation Script (about 13 minutes)

**Teen bolne wale, time lagbhag barabar (~4-4.5 min each):**
- **Ishika** (simple parts): problem, Driver demo + HUD + trip scorecard, 24-hour forecast, closing
- **Mukund** (technical): "hardcoded nahi hai" ka proof (danger points + physics), behaviour AI, Model Lab, hotspots, Real UK data
- **Khushi** (technical): Any place (real roads), Authority tab: black spots, Shapley, cheapest safe plan, budget

> **Demo se 5 min pehle:**
> 1. `venv\Scripts\activate` → `python app.py` → browser mein http://127.0.0.1:5000
> 2. Volume ON (voice alerts). Browser zoom 100%, window full screen.
> 3. Authority tab mein **Reset fixes** dabao (purane fixes saaf).
> 4. Top bar: **Hour = 23**, **Weather = Heavy rain**, **Weekend ✔**.
> Internet na ho to bhi chalega: live weather, forecast ka asli mausam aur Any place band honge, baaki sab offline hai (screen par likha aata hai).

---

## 1. ISHIKA: Problem aur solution (0:00 to 1:15)

"Good morning sir. Humara project hai **Road Safety AI**. MoRTH ki 2022 report ke hisaab se India mein ek saal mein lagbhag 4.6 lakh road accidents hue aur 1.68 lakh logon ki maut hui. Matlab har ghante karib 19 log.

Zyaadatar accidents kuch hi jagahon par baar-baar hote hain, inhe **black spots** kehte hain. Jaise college ke paas ek tight mod ho jahan raat ko light nahi hai.

Humara system teen logon ki madad karta hai:
1. **Driver**: khatarnak jagah aane se *pehle* voice alert, English aur Hindi mein, aur ek safer route.
2. **Traffic authority**: kaunsi sadak sabse khatarnak hai, kyun hai, aur kam budget mein kya theek karein.
3. **Analyst**: poora model evaluation.

Ek baat hum pehle hi saaf bata dein: road-risk model **synthetic data** par trained hai, kyunki India ka crash-level data public nahi hai. Lekin crash kitna gambhir hoga (severity), wo model **asli UK sarkari data ke 1 lakh crashes** par trained hai. Ye sab app mein likha hai."

## 2. ISHIKA: Driver demo + HUD + scorecard (1:15 to 3:30)

**Click:** Driver tab. Route planner mein **Pari Chowk → Bennett University** pehle se hai → **Plan**.

"Do route milte hain: **Fastest** aur **Safest**. Jaise Google Maps sabse tez rasta batata hai, hum sabse *surakshit* rasta bhi batate hain."

**Click:** **Fastest** card. Map par laal **⚠1, ⚠2** dikhao, aur neeche ki list.

"Ye laal number wale nishaan **danger points** hain. Gaadi **sirf yahin** bolegi, baaki raste chup rahegi. Peele dots sirf screen par caution hain, unpar voice nahi aati."

**Click:** Demo speed **10×** → **▶ Start**.

"Dekhiye, gaadi ka muh bhi usi taraf hai jidhar wo ja rahi hai."
*(Voice aaye tab:)* "Danger point 1 se pehle alert aaya, aur reason bhi bataya: jaise weather ya history of accidents."

**Dikhao:** map par neeche-left **HUD** (car ke dashboard jaisa).
"Ye driver ka dashboard hai: gaadi ki speed aur saath mein **advised speed ka sign**. Speed zyada ho to number laal ho jaata hai. Neeche bar batata hai **agla danger point kitni door hai**, aur andar pahunchte hi likha aata hai **IN DANGER ZONE**."

**Click:** top bar mein **EN ke bagal wala Hindi button** dabao. Agle danger point par Hindi voice aayegi.
"Hindi mein bhi, taaki har driver samajh sake."

*(Gaadi Bennett pahunche to:)* **🏁 Trip scorecard** apne aap khulta hai.
"Jaise cricket match ke baad scorecard aata hai, waise hi har trip ke baad driver ka **safety score** 100 mein se. Kitna time advised speed se upar chale, kitna time thake/aggressive the, kitne critical alerts aaye. Formula screen par likha hai, ye simple rule hai, ML model nahi. Neeche tips bhi milti hain." → **Close**.

## 3. ISHIKA: 24-ghante ka risk forecast (3:30 to 4:15)

**Click:** Reset. Driver tab mein **🔮 Next 24 h risk forecast** card → **▶ Play on map**.

"Jaise weather app batata hai ki kal baarish hogi, waise hi ye batata hai ki **agle 24 ghante mein kaunsi sadak kab khatarnak hogi**. Mausam asli forecast se aata hai (Open-Meteo), aur har ghante ke liye humara AI har sadak ka risk nikalta hai. Map par ghante-ghante rang badal rahe hain. Neeche likha hai sabse khatarnak ghanta kaunsa hai aur travel ke liye sabse safe ghanta kaunsa."
*(Internet na ho to card par likha aata hai ki forecast nahi mila aur chuna hua weather use ho raha hai.)*

---

## 4. MUKUND: "Ye hardcoded nahi hai" (4:15 to 6:30)

"Sir, pichli baar lag sakta tha ki alerts hardcoded hain, isliye ab hum dikhate hain ki voice **kab aur kyun** bolti hai.

1. Model har road stretch ki **accident probability** nikalta hai, abhi ke ghante, mausam aur weekend ke hisaab se.
2. Jo stretch **HIGH** band mein hai, wahi **danger point** banta hai. Do HIGH stretch saath-saath hon to ek hi zone banta hai, aur ek hi baar bolta hai.
3. Medium stretch par sirf screen par caution aata hai."

**Click (proof):** Top bar mein **Hour = 13, Weather = Clear**.
"Dopahar, saaf mausam: list mein likha hai **No danger points**, gaadi chup rahegi."

**Click:** **Hour = 23, Weather = Heavy rain** wapas karo.
"Raat aur baarish: danger points wapas aa gaye. Raasta wahi hai, sirf conditions badli. Hardcoded hota to ye nahi badalta. Ye humare automated test mein bhi check hota hai."

**Physics:** "Alert *kitni door* pehle aaye, ye bhi physics se nikalta hai:
**Stopping distance = v × reaction time + v² / (2·μ·g)**.
Baarish mein friction μ 0.70 se 0.35 ho jaata hai, stopping distance badhti hai, isliye alert aur pehle aata hai. Neeche stopping distance aur look-ahead live dikh rahe hain."

**Click:** Driver state **😴 Drowsy** → Start.
"Behaviour AI 9 sensor features dekhta hai: PERCLOS (aankh kitni der band), yawns, lane deviation, harsh braking. Sensors abhi **simulated** hain. Drowsy hone par **ek baar** driver warning aati hai, aur drowsy driver HIGH danger point par aaye to alert **CRITICAL** ho jaata hai. Ise **alert fusion** kehte hain."

## 5. MUKUND: Model Lab + hotspots + Real UK data (6:30 to 9:00)

**Click:** 🧠 Model Lab.

"Humne 5 models compare kiye: Logistic Regression baseline, Random Forest, Extra Trees, Hist Gradient Boosting aur Neural Net.
- **Temporal split**: 2021-22 par train, 2023 par validate, 2024 par test. Future ka data training mein nahi gaya.
- Winner: **Hist Gradient Boosting**. 2024 test par ROC-AUC **0.912**, PR-AUC **0.689** (baseline 0.675), recall **84%**, precision **43%**.
- Accidents rare hain (13%), isliye accuracy nahi, **PR-AUC** se model chuna.
- Threshold aisa rakha ki 85% khatarnak cases pakde jaayein: ek khatarnak sadak miss karna ek extra alarm se zyada mehenga hai.
- **Isotonic calibration**: model 30% bole to sach mein lagbhag 30% ho."

**Click:** 📊 Analytics. Map ke layer box mein **Hotspot clusters (DBSCAN)** on karo.
"Purane crashes par **DBSCAN** clustering se hotspots nikale. Raat, weekend aur monsoon mein accidents zyada hain. Ye data synthetic hai, upar label laga hai."

**Click:** Analytics mein **🇬🇧 Real UK data (STATS19)**.
"Ab **asli data**: UK Department for Transport ka STATS19, 2024 ke **1,00,924 police-reported crashes**, jinme 1,502 fatal. Isse humne **severity model** train kiya jo app ab use karta hai: macro-F1 **0.315**, baseline 0.288, fatal crashes ka 52% recall. Number chhota lagta hai, par sirf road, time aur mausam se severity predict karna mushkil hai, aur hum jo aaya wahi bata rahe hain.

**Dekhiye light condition wala chart:** andhere mein bina street light ke **4.6% crashes fatal**, din mein sirf **1.25%**. Yaani lagbhag 3.7 guna. Isiliye Authority tab LED lighting recommend karta hai."

**Scroll:** London ka map.
"Yahan asli data par DBSCAN: 150 metre ke andar ek saal mein 6 ya zyada serious/fatal crashes = black spot. Ye MoRTH ke rule (500 metre, 3 saal, 5 crashes) ke kareeb hai. London mein **11 asli black spots** mile."

---

## 6. KHUSHI: Any place: asli sadkein (9:00 to 10:00)

**Click:** Driver tab → **🌍 Any place (real roads)** → **Plan on real roads**.

"Demo network ke alawa hum **kisi bhi asli jagah** ka route le sakte hain. OpenStreetMap se jagah dhoondhte hain, OSRM se asli road route aata hai. Har route ~500 metre ke tukdon mein kaata jaata hai, aur har tukde ka AI risk nikalta hai. Danger points yahan bhi wahi rule follow karte hain.
Imaandaari se: asli sadak par **curvature, junctions aur road class measure** hote hain; lighting, potholes aur crash history **estimate** hote hain."
*(Internet na ho to: "Ye feature internet maangta hai, demo network offline backup hai.")*

**Click:** wapas **🧪 Demo network**.

## 7. KHUSHI: Authority tab (10:00 to 12:45)

**Click:** 🏛️ Authority.

"Ye traffic police ya NHAI ke liye hai. Black spots **expected harm** se rank hote hain: accident ki probability × kitna gambhir hoga. 'Kitna gambhir' wala hissa asli UK crash data par trained model se aata hai."

**Click:** **#1** black spot par **Explain**.

"Ye **Shapley values** hain, game theory se. 12 factor groups ke saare 4,096 combinations try karke nikalta hai ki har factor ne risk kitna badhaya. Laal = risk badhaya, hara = ghataya. Matlab AI *kahan* ke saath *kyun* bhi batata hai."

**Click:** neeche **🎯 Find cheapest safe plan**. (#1 par raat + heavy rain mein jawab aata hai: ₹32 lakh lagake bhi HIGH se bahar nahi nikalta.)

"Ye **counterfactual explanation** hai. Sawaal hai *'sabse kam paise mein kya badlein ki ye sadak safe ho jaaye?'* System saare fix combinations try karta hai (yahan 256) aur sabse sasta combo chunta hai. Is #1 spot par imaandaar jawab hai: road fix se bhi ye HIGH hi rehta hai."

**Click:** drawer band karo → **#5** black spot → Explain → **🎯 Find cheapest safe plan**. (Yahan aata hai: HIGH → MEDIUM, sirf **LED street lighting ₹4 lakh**.)

"Aur yahan sirf ₹4 lakh ki lighting se ye stretch HIGH se nikal jaata hai. **Apply this plan** dabao, map turant update hota hai."

**Bolna (honest point):** "Raat aur heavy rain mein LOW tak sirf engineering se nahi pahunch sakte, mausam ko road fix nahi kar sakta. Ye system khud saaf batata hai. Isiliye infrastructure ke saath driver alerts bhi zaroori hain."
*(Optional, agar examiner pooche: Hour 21, Weather Clear karke #2 spot par try karo: MEDIUM se LOW sirf ₹80k ke chevron signs se.)*
*(Numbers thode alag dikhein to ghabrana nahi: ye abhi ke month aur Reset fixes par depend karte hain.)*

**Click:** drawer band karo → Budget **₹50 lakh → Optimise → Apply this plan**.

"Sarkar ka budget limited hai. Ye **0/1 knapsack** dynamic programming hai: ₹50 lakh mein kaunse fixes lagayein taaki poore network ka sabse zyada harm kam ho. Plan apply karte hi map aur ranking update hote hain. Fix costs illustrative assumptions hain."

*(Time ho to:)* **Click:** **🖨 Report**. "Ek click mein authority ke liye printable audit report: top black spots, kyun, kaunsa fix, aur top 5 ka sabse sasta plan. Isse PDF bana ke meeting mein le ja sakte hain."

---

## 8. ISHIKA: Closing (12:45 to 13:15)

"Sir, summary: humara system **predict** karta hai (kahan aur kab khatra hai, agle 24 ghante tak), **explain** karta hai (kyun), **alert** karta hai (sirf asli danger points par), aur **plan** karta hai (kam budget mein sabse zyada fayda).

Limitations hum maante hain: road-risk model synthetic data par hai (severity model asli UK data par), driver sensors simulated hain, aur fix costs assumption hain.
Aage: iRAD jaisa asli Indian crash data, phone camera se asli drowsiness detection, aur MoRTH ke tables se validation. Thank you!"

---

### Agar kuch atak jaaye
- **Voice nahi aayi:** "Browser ka speech engine hai. Alert banner aur Alert log mein dikh raha hai."
- **Internet gaya:** "Live weather, forecast ka mausam aur Any place online features hain; core AI, routing, danger points aur alerts offline chalte hain."
- **Page atka:** F5 (refresh). Server ko kuch nahi hota.

---

# Viva: naye features ke likely sawaal (simple jawab)

### A. Danger points + gaadi ki direction (Mukund)
1. **Q: Kaise pata ki alerts hardcoded nahi hain?**
   A: Danger point = jo stretch model ke hisaab se HIGH band mein hai (probability ≥ high threshold). Hour ya weather badlo, danger points badal jaate hain: dopahar clear mein 0, raat baarish mein 2. Ek automated test bhi ye check karta hai.
2. **Q: HIGH threshold kaise chuna?**
   A: 2023 validation data par. Alert threshold 85% recall ke liye, aur HIGH threshold aisa ki asli accident conditions ka sabse risky aadha hissa (50% recall) HIGH mein aaye. 2024 test data ko chhua nahi.
3. **Q: Gaadi ki direction kaise nikalte ho?**
   A: Gaadi ki abhi ki position aur 25 metre aage ke point ke beech ka bearing (compass angle) nikalte hain, aur car icon ko utna ghuma dete hain. Position bhi points ke beech smooth interpolate hoti hai.

### B. 24-hour risk forecast (Ishika simple, Mukund technical)
1. **Q: Forecast ka data kahan se aata hai?**
   A: Mausam Open-Meteo ke asli hourly forecast se aata hai (free, bina key). Uska weather code, baarish aur visibility humari 4 categories mein map hote hain (clear, rain, heavy rain, fog). Phir har ghante ke liye model har sadak score karta hai: 24 × 48 predictions.
2. **Q: Ye forecast kitna sahi hai?**
   A: Mausam asli forecast hai, lekin risk model synthetic data par trained hai. Isliye ye *relative* risk dikhata hai (kaunsa ghanta zyada khatarnak hai), asli accident ki ginti nahi. Ye card par bhi likha hai.
3. **Q: Internet na ho to?**
   A: Har ghante ke liye top bar ka chuna hua weather use hota hai, aur card par saaf likha aata hai "forecast unavailable".

### C. Cheapest safe plan, ya counterfactual (Khushi)
1. **Q: Counterfactual explanation kya hai?**
   A: "Sabse chhota badlaav jisse model ka faisla badal jaaye." Yahan: sabse sasta fixes ka combo jo stretch ko HIGH/MEDIUM se LOW kar de. Shapley batata hai *kyun* risky hai, counterfactual batata hai *kya karein*.
2. **Q: Sabse sasta kaise guarantee karte ho?**
   A: Exhaustive search. 9 fixes ke saare subsets (2⁹ = 512) ek batch mein score karte hain, phir jo target band tak pahunche unme sabse kam cost wala. Test check karta hai ki plan ka koi bhi fix hatao to target nahi milta.
3. **Q: Budget optimiser se kya fark hai?**
   A: Budget optimiser poore network ke liye hai (knapsack, kaunsi sadak par kya). Counterfactual ek sadak ke liye hai, ek specific condition (jaise raat + baarish) mein. Aur jab LOW possible hi nahi, to wo saaf bolta hai, jaise heavy rain mein: tab driver alerts zaroori hain.

### D. Driving HUD + trip scorecard (Ishika simple)
1. **Q: Trip score kaise nikalta hai? Kya ye ML hai?**
   A: Nahi, simple aur transparent rule hai: 100 − 60 × (advised speed se upar chalne ka time share) − 60 × (drowsy/aggressive time share) − 5 × (critical alerts). Formula screen par likha hai.
2. **Q: Advised speed kahan se aati hai?**
   A: Physics se: sadak ka mod (curvature) aur mausam ka friction. Baarish ya andhera ho to advised speed kam ho jaati hai, aur ye speed limit se kabhi zyada nahi hoti.
3. **Q: "Next danger" countdown kya hai?**
   A: Route par agla HIGH danger point kitne metre door hai. Bar par stopping distance ka marker hai, uske andar aate hi voice alert bolta hai.

### E. Real UK data (Mukund)
1. **Q: UK ka data kyun, India ka kyun nahi?**
   A: India ka crash-level data (iRAD) public nahi hai; MoRTH sirf state-level totals deta hai. UK STATS19 open licence par har crash ki location, time, mausam, light aur severity deta hai.
2. **Q: Road-risk model bhi UK data par kyun nahi?**
   A: STATS19 mein sirf crash hote hain, safe nikli gaadiyon (traffic exposure) ka data nahi. Probability seekhne ke liye dono chahiye. Isliye UK data se sirf severity seekhi; road-risk synthetic hai, aur ye saaf likha hai.
3. **Q: Fatal 56% kaise? Asli mein to 1.5% hi fatal hote hain.**
   A: Model class-balanced hai, taaki rare fatal crash ignore na ho. Isliye uska fatal % ek relative score hai (do sadakon ko compare karne ke liye), asli share nahi. Ye app mein bhi likha hai.

### F. Audit report (Khushi)
1. **Q: Report ke numbers kahan se aate hain?**
   A: Wahi API jo app use karta hai: dashboard ranking, model metrics aur top 5 ke liye counterfactual search. Koi alag ya hardcoded number nahi; conditions badlo to report badal jaati hai.
