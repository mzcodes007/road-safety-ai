# Road Safety AI v2: Final Evaluation Script (about 15 minutes)

**Teen bolne wale, time lagbhag barabar (~5 min each):**
- **Ishika** (simple parts): intro screen + problem, Ask Road AI, Driver demo + AI dashcam + HUD + trip scorecard, 24-hour forecast, closing
- **Mukund** (technical): "hardcoded nahi hai" ka proof (danger points + physics), behaviour AI, Model Lab + AI Playground, hotspots, Real UK data
- **Khushi** (technical): Any place + AI scan of real roads, Authority tab: Shapley, cheapest safe plan, budget, patrol deployment, report

> **Demo se 5 min pehle:**
> 1. `venv\Scripts\activate` → `python app.py` → browser mein **http://127.0.0.1:5000/?intro=1** (intro screen ke saath khulega)
> 2. Volume ON (voice alerts). Browser zoom 100%, window full screen. Mic chahiye to browser ko mic permission de do (warna text type karna).
> 3. Intro par **🚀 Launch the dashboard** dabao → Authority tab mein **Reset fixes** dabao (purane fixes saaf) → page refresh karke wapas `/?intro=1` khol do.
> 4. Internet na ho to bhi chalega: live weather, forecast ka asli mausam, Any place aur live road scan band honge (scan saved OSM snapshot se chalega agar woh bana hai), baaki sab offline hai, aur screen par saaf likha aata hai.

---

## 1. ISHIKA: Intro screen, problem aur solution (0:00 to 1:15)

**Screen par:** intro page khula hai, numbers gin rahe hain.

"Good morning sir. Humara project hai **Road Safety AI**. Screen par jo numbers chal rahe hain, wo MoRTH ki 2022 report ke hain: India mein ek saal mein lagbhag **4.6 lakh road accidents** aur **1.68 lakh maut**, yaani har ghante karib **19 log**, ya lagbhag har 3 minute mein ek. Neeche timer dikha raha hai ki ye page kitni der se khula hai.

Zyaadatar accidents kuch hi jagahon par baar-baar hote hain, inhe **black spots** kehte hain. Humara system teen logon ki madad karta hai: **driver** (khatarnak jagah se pehle voice alert aur safer route), **traffic authority** (kaunsi sadak khatarnak, kyun, aur kam budget mein kya theek karein, police kahan khadi karein), aur **analyst** (poora model evaluation).

Ek baat pehle hi saaf: road-risk model **synthetic data** par trained hai, kyunki India ka crash-level data public nahi hai. Crash kitna gambhir hoga (severity), wo model **asli UK sarkari data ke 1 lakh crashes** par trained hai. Ye sab app mein likha hai."

**Click:** **🚀 Launch the dashboard** (intro band).

## 2. ISHIKA: Ask Road AI (1:15 to 2:00)

**Click:** upar header mein **Ask Road AI** box (ya 🎙️ mic). Type ya bolo:
`raat 11 baje weekend pe tez baarish mein Pari Chowk se Bennett ka safe rasta`

"Driver ko menu dhoondhna nahi padta. Hinglish mein bolo, aur app khud samajhta hai: **time 23:00, weather heavy rain, weekend, route Pari Chowk se Bennett, safest**. Dekhiye top bar khud set ho gaya aur route plan ho gaya, aur jawab bol kar bhi batata hai.

Imaandaari se: ye **LLM nahi hai**, ek rule-based keyword parser hai jo English aur Roman Hinglish samajhta hai. Isliye ye **offline** chalta hai aur kabhi galat cheez invent nahi karta. Jo samajh aaya wahi neeche likha aata hai."

*(Aur commands, time ho to: `sabse khatarnak sadak kaunsi hai`, `police kahan khadi karein`.)*

## 3. ISHIKA: Driver demo + AI dashcam + HUD + scorecard (2:00 to 4:15)

**Click:** **Fastest** route card. Map par laal **⚠1, ⚠2** dikhao, aur neeche ki list.

"Do route milte hain: Fastest aur Safest. Ye laal number wale nishaan **danger points** hain. Gaadi **sirf yahin** bolegi, baaki raste chup rahegi. Peele dots sirf screen par caution hain."

**Click:** **🎥 Dashcam** tick → Demo speed **10×** → **▶ Start**.

"Ye **AI dashcam view** hai: driver ki nazar se aage ki sadak. Sadak ke kinaare ki lines ka rang model ka risk band hai (hara, peela, laal), aur danger point se pehle upar **⚠ sign board** aata hai ki kitne metre door hai. Raat hai to aasmaan andhera, baarish hai to baarish dikhti hai. Danger zone ke andar screen laal flash karti hai.
Imaandaari se: ye **asli camera nahi** hai, route ki geometry aur model ke bands ka visualisation hai."

*(Voice aaye tab:)* "Danger point 1 se pehle alert aaya, aur reason bhi bataya, jaise weather ya history of accidents. Gaadi ka muh bhi usi taraf hai jidhar wo ja rahi hai."

**Dikhao:** map par **HUD**. "Ye driver ka dashboard hai: speed ke saath **advised speed ka sign**, speed zyada ho to laal. Neeche bar: **agla danger point kitni door hai**, andar pahunchte hi **IN DANGER ZONE**."

**Click:** top bar mein **EN ke bagal wala Hindi button**. "Hindi mein bhi, taaki har driver samajh sake."

*(Gaadi Bennett pahunche to:)* **🏁 Trip scorecard** khulta hai.
"Jaise cricket match ke baad scorecard, waise har trip ke baad driver ka **safety score** 100 mein se. Formula screen par likha hai, ye simple rule hai, ML model nahi." → **Close**.

## 4. ISHIKA: 24-ghante ka risk forecast (4:15 to 5:00)

**Click:** Reset. Driver tab mein **🔮 Next 24 h risk forecast** → **▶ Play on map**.

"Jaise weather app batata hai ki kal baarish hogi, waise hi ye batata hai ki **agle 24 ghante mein kaunsi sadak kab khatarnak hogi**. Mausam asli forecast se aata hai (Open-Meteo), aur har ghante humara AI har sadak ka risk nikalta hai. Neeche likha hai sabse khatarnak ghanta aur travel ke liye sabse safe ghanta."
*(Internet na ho to card par likha aata hai ki forecast nahi mila aur chuna hua weather use ho raha hai.)*

---

## 5. MUKUND: "Ye hardcoded nahi hai" (5:00 to 6:45)

"Sir, pichli baar lag sakta tha ki alerts hardcoded hain, isliye ab hum dikhate hain ki voice **kab aur kyun** bolti hai.
1. Model har road stretch ki **accident probability** nikalta hai, abhi ke ghante, mausam aur weekend ke hisaab se.
2. Jo stretch **HIGH** band mein hai, wahi **danger point** banta hai. Do HIGH stretch saath hon to ek hi zone, ek hi alert.
3. Medium stretch par sirf screen par caution."

**Click (proof):** Top bar mein **Hour = 13, Weather = Clear**.
"Dopahar, saaf mausam: list mein likha hai **No danger points**, gaadi chup rahegi."

**Click:** **Hour = 23, Weather = Heavy rain** wapas.
"Raat aur baarish: danger points wapas. Raasta wahi, sirf conditions badli. Hardcoded hota to ye nahi badalta. Ye automated test mein bhi check hota hai."

**Physics:** "Alert *kitni door* pehle aaye, ye physics se: **Stopping distance = v × reaction time + v² / (2·μ·g)**. Baarish mein friction μ 0.70 se 0.35 ho jaata hai, stopping distance badhti hai, isliye alert aur pehle aata hai."

**Click:** Driver state **😴 Drowsy** → Start.
"Behaviour AI 9 sensor features dekhta hai: PERCLOS (aankh kitni der band), yawns, lane deviation, harsh braking. Sensors abhi **simulated** hain. Drowsy driver HIGH danger point par aaye to alert **CRITICAL** ho jaata hai: ise **alert fusion** kehte hain."

## 6. MUKUND: Model Lab + AI Playground (6:45 to 8:45)

**Click:** 🧠 Model Lab. Sabse upar **🧪 AI Playground** card.

"Ye **AI Playground** hai: hum khud ek sadak banate hain aur model ko live sochte hue dekhte hain. Ye wahi model hai jo poora app use karta hai, aur neeche wahi exact Shapley explanation."

**Click:** **🎓 College gate at night** preset.
"Tight mod, bheed, street light nahi, school zone, raat 11 baje heavy rain: model bolta hai **HIGH, lagbhag 97%**. Advised speed sirf 40 km/h."

**Click:** **🔧 Fix it: lights + median + resurface**.
"Lights lagaye, median banaya, sadak theek ki, phir bhi **HIGH hi** hai (~96%). Kyun? Shapley bars dekhiye: raat aur heavy rain ka hissa sabse bada hai. Model imaandaar hai: mausam ko engineering theek nahi kar sakti. Ye wahi baat hai jo Authority tab mein bhi aayegi."

**Click:** top bar **Hour = 13, Weather = Clear** → (playground update) "Dopahar saaf mausam mein wahi fixed sadak **LOW** (~8%)." Phir **🛣️ Good expressway** preset dikhao (LOW), aur wapas **Hour = 23, Heavy rain** kar do. Neeche **24-ghante ka curve** bhi dikhao: raat mein risk upar.

"Ab models ki baat. Humne 5 models compare kiye: Logistic Regression, Random Forest, Extra Trees, Hist Gradient Boosting aur Neural Net.
- **Temporal split**: 2021-22 train, 2023 validate, 2024 test. Future ka data training mein nahi gaya.
- Winner **Hist Gradient Boosting**: 2024 test par ROC-AUC **0.912**, PR-AUC **0.689** (baseline 0.675), recall **84%**, precision **43%**.
- Accidents rare hain (13%), isliye accuracy nahi, **PR-AUC** se model chuna.
- **Isotonic calibration**: model 30% bole to sach mein lagbhag 30% ho."

## 7. MUKUND: Hotspots + Real UK data (8:45 to 10:00)

**Click:** 📊 Analytics. Layer box mein **Hotspot clusters (DBSCAN)** on.
"Purane crashes par **DBSCAN** se hotspots. Ye data synthetic hai, upar label laga hai."

**Click:** **🇬🇧 Real UK data (STATS19)**.
"Ab **asli data**: UK ka STATS19, 2024 ke **1,00,924 police-reported crashes**, jinme 1,502 fatal. Isse humne **severity model** train kiya jo app use karta hai: macro-F1 **0.315** (baseline 0.288), fatal recall 52%. Light wala chart: andhere mein bina street light ke **4.6% crashes fatal**, din mein **1.25%**, lagbhag 3.7 guna. Isiliye Authority tab LED lighting recommend karta hai. London mein asli data par DBSCAN se **11 black spots** mile."

---

## 8. KHUSHI: Any place + AI scan of real roads (10:00 to 11:15)

**Click:** Driver tab → **🌍 Any place (real roads)** → **Plan on real roads**.
"Demo network ke alawa **kisi bhi asli jagah** ka route: OpenStreetMap se jagah, OSRM se asli road route, ~500 metre ke tukde, har tukde ka AI risk. Danger points yahan bhi wahi rule."

**Click:** map par **🛰️ AI-scan roads in view** button (Greater Noida dikh raha ho).
"Ab sirf ek route nahi, **screen par dikh rahi har asli sadak** ko AI scan karta hai. OpenStreetMap (Overpass API) se saari sadkein aati hain, har sadak ~400 metre ke tukdon mein katti hai, har tukde ka **curvature, junctions aur road class measure** hota hai, aur model har tukde ko rang deta hai. Neeche badge batata hai kitne km scan hue aur kitne HIGH. Map zyada zoomed-out ho to beech ka ~5×5 km scan karta hai, dashed box mein.
Imaandaari se: lighting, potholes aur crash history **estimate** hain (OSM mein street-light tag ho to wo use hota hai). Internet na ho to saved snapshot se chalta hai, aur badge par likha aata hai."

**Click:** wapas **🧪 Demo network**.

## 9. KHUSHI: Authority tab (11:15 to 13:45)

**Click:** 🏛️ Authority.
"Ye traffic police ya NHAI ke liye hai. Black spots **expected harm** se rank hote hain: accident ki probability × kitna gambhir hoga (severity asli UK data wale model se)."

**Click:** **#1** black spot → **Explain**.
"Ye **Shapley values** hain, game theory se. 12 factor groups ke saare 4,096 combinations try karke nikalta hai ki har factor ne risk kitna badhaya. Laal = badhaya, hara = ghataya."

**Click:** **🎯 Find cheapest safe plan**. (#1 par raat + heavy rain mein: ₹32 lakh lagake bhi HIGH hi.)
"Ye **counterfactual explanation** hai: *sabse kam paise mein kya badlein ki sadak safe ho jaaye?* Saare fix combinations try karke sabse sasta chunta hai. Is #1 spot par imaandaar jawab: road fix se bhi HIGH hi rehta hai, wahi jo Playground mein dikha."

**Click:** drawer band → **#5** → Explain → **🎯 Find cheapest safe plan** (HIGH → MEDIUM, sirf **LED street lighting ₹4 lakh**) → **Apply this plan**.
"Yahan sirf ₹4 lakh ki lighting se stretch HIGH se nikal jaata hai, aur map turant update hota hai."

**Click:** drawer band → Budget **₹50 lakh → Optimise → Apply this plan**.
"Budget limited hai. Ye **0/1 knapsack** dynamic programming hai: ₹50 lakh mein kaunse fixes lagayein taaki poore network ka sabse zyada harm kam ho. Fix costs illustrative assumptions hain."
*(Numbers thode alag dikhein to ghabrana nahi: ye month aur Reset fixes par depend karte hain.)*

## 10. KHUSHI: Patrol deployment (13:45 to 14:45)

**Click:** Authority mein **🚓 Patrol & ambulance deployment** card: **Units 3, Reach within 2 min** → **🚓 Deploy**.

"Road fix mein mahine lagte hain, lekin **aaj raat** ke liye police aur ambulance kahan khadi karein? Map par 🚓 units aa gaye, aur har unit ke ghere mein wo sadkein hain jahan wo **2 minute mein** pahunch sakti hai (speed limit par, Dijkstra se).
Ye **maximum coverage** problem hai. Humne har possible jagah ka combination try kiya: 30 junctions mein se 3 = **4,060 placements**, exhaustive search, isliye ye exact best hai. Result: network ke expected harm ka lagbhag **62% cover**, jabki random jagah khadi karne par sirf **~34%**. Greedy method bhi compare kiya, wo optimum ka ~99.7% deta hai."

*(Time ho to:)* **Click:** **🖨 Report**. "Ek click mein printable audit report: top black spots, kyun, kaunsa fix, aur top 5 ka sabse sasta plan."

---

## 11. ISHIKA: Closing (14:45 to 15:15)

"Sir, summary: humara system **predict** karta hai (kahan aur kab khatra hai, agle 24 ghante tak, kisi bhi asli sadak par), **explain** karta hai (kyun, aur Playground mein live), **alert** karta hai (sirf asli danger points par, Hindi mein bhi, dashcam ke saath), aur **plan** karta hai (kam budget mein fixes, aaj raat ke liye patrol).

Limitations hum maante hain: road-risk model synthetic data par hai (severity asli UK data par), driver sensors simulated hain, fix costs assumption hain, Ask Road AI keyword parser hai, aur dashcam visualisation hai, camera nahi.
Aage: iRAD jaisa asli Indian crash data, phone camera se asli drowsiness detection, aur MoRTH ke tables se validation. Thank you!"

---

### Agar kuch atak jaaye
- **Voice nahi aayi:** "Browser ka speech engine hai. Alert banner aur Alert log mein dikh raha hai."
- **Mic kaam nahi kar raha:** wahi command box mein type kar do.
- **Internet gaya:** "Live weather, forecast ka mausam, Any place aur live scan online features hain; core AI, routing, danger points, alerts, Playground aur patrol offline chalte hain."
- **Scan slow / error:** "OpenStreetMap ka public server busy hai", aur aage badh jao.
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

### G. Intro screen + Ask Road AI (Ishika)
1. **Q: Intro ke numbers kahan se hain?**
   A: MoRTH ki "Road Accidents in India 2022" report: 4,61,312 accidents, 1,68,491 maut. 1,68,491 / 365 / 24 = karib 19 maut har ghante, yaani lagbhag har 3 minute mein ek.
2. **Q: Ask Road AI kya ChatGPT jaisa hai?**
   A: Nahi. Ye rule-based keyword parser hai (`nlu.py`): "baje/pm/raat" se time, "tez baarish/kohra" se weather, "X se Y" se route, "police/khatarnak/scan" se action. LLM nahi hai, isliye offline chalta hai aur kuch invent nahi karta; jo samjha wahi screen par likhta hai.
3. **Q: Voice input kaise?**
   A: Browser ka Web Speech API (en-IN). Bola hua text wahi parser padhta hai, aur jawab speechSynthesis se bolta hai.

### H. AI dashcam (Ishika simple, Mukund technical)
1. **Q: Kya ye asli camera hai?**
   A: Nahi. Route ki geometry (aage ke 600 m points) ko perspective projection se canvas par banate hain. Kinaare ki lines ka rang model ka band hai, sign boards danger points hain. Asli camera aage ka kaam hai.
2. **Q: Raat aur baarish kaise dikhte hain?**
   A: Top bar ki conditions se: hour raat ka ho to andhera aasmaan, heavy rain/fog ho to baarish ki lines ya dhund. Yaani wahi conditions jo model ko di gayi hain.

### I. AI Playground (Mukund)
1. **Q: Playground ka model alag hai kya?**
   A: Nahi, wahi calibrated Hist Gradient Boosting jo poora app use karta hai (`POST /api/whatif`). Sliders se road attributes aate hain, top bar se conditions, aur wahi exact Shapley (4,096 coalitions) aur severity model chalte hain. Test check karta hai ki playground aur network ka score same hai.
2. **Q: Fix karne ke baad bhi HIGH kyun?**
   A: Raat 11 baje heavy rain mein sabse bada Shapley hissa weather aur time ka hai. Road fix sirf road wale factors badalta hai. Dopahar clear mein wahi sadak LOW ho jaati hai. Isliye infrastructure ke saath driver alerts zaroori hain.

### J. AI scan of real roads (Khushi)
1. **Q: Scan mein kya measure hota hai?**
   A: OpenStreetMap Overpass API se har sadak ki geometry aati hai. Usse curvature (mod), junctions (do ya zyada sadkon ke common nodes), road class (highway tag) aur, agar ho, street-light (`lit` tag) measure hote hain. Potholes, traffic, crash history us road class ki typical value se estimate hote hain.
2. **Q: Internet na ho ya Overpass down ho to?**
   A: 3 public mirrors try karte hain chhote timeouts ke saath; sab fail hon to saved OSM snapshot (Pari Chowk se Bennett ka area) use hota hai, aur badge par likha aata hai. Snapshot ke bahar ho to saaf error message.
3. **Q: Bahut bada area kyun nahi?**
   A: Public server par load na pade aur scan jaldi ho, isliye max ~6×6 km; zyada zoomed-out ho to beech ka 5×5 km scan hota hai.

### K. Patrol deployment (Khushi)
1. **Q: Ye kaunsi problem hai?**
   A: Maximum coverage location problem: k units aise rakho ki T minute mein pahunchne layak sadkon ka total expected harm sabse zyada ho. Travel time Dijkstra se, speed limit par.
2. **Q: Optimal kaise pata?**
   A: Exhaustive search: 30 junctions mein se 3 = 4,060 combinations, sab try kiye (bitmask se fast). Greedy bhi chalaya (theory mein kam se kam 63% of optimum, yahan ~99.7%) aur random baseline (~34% vs ~62%). Test chhote k par brute force se check karta hai.
3. **Q: Asli police ke liye?**
   A: Harm synthetic-trained model se hai aur travel speed limit par maana hai (traffic nahi). Idea dikhata hai; asli use ke liye live traffic aur asli crash data chahiye.
