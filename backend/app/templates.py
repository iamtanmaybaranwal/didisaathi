"""Every Hindi message a didi, leader or buyer hears or reads.

The {} slots are filled by code, never by the LLM. TTS reads exactly the text that is sent.
Style: at most 2 short sentences, digits for numbers, ₹ before amounts, always end with what to say next.
"""
from __future__ import annotations

from datetime import date, datetime

T = {
    # onboarding
    "consent": "दीदी साथी आपका नाम, फ़ोन नंबर और काम का हिसाब रखेगा, ताकि आपको सही पैसा मिले। ये जानकारी किसी ख़रीदार को नहीं दी जाएगी। मंज़ूर हो तो 'हाँ' बोलिए।",
    "consent_ok": "धन्यवाद {name} दीदी! आप दीदी साथी से जुड़ गईं।",
    # buyer side
    "welcome_buyer": "नमस्ते! मैं दीदी साथी हूँ, {group} की ओर से। ऑर्डर के लिए बताइए: क्या चाहिए, कितने, और कब तक।",
    "ask_missing": "ऑर्डर के लिए {missing} भी बताइए।",
    "order_received_buyer": "आपका ऑर्डर मिला: {qty} {product}, {deadline} तक। दाम जल्दी भेजती हूँ।",
    "quote_to_buyer": "{group}: {qty} {product} का दाम {price} प्रति पीस, कुल {total}। डिलीवरी {deadline} तक। मंज़ूर हो तो 'हाँ' बोलिए।",
    "counter_rejected_buyer": "माफ़ कीजिए, {price} प्रति पीस से कम नहीं हो पाएगा। {price} पर मंज़ूर हो तो 'हाँ' बोलिए।",
    "buyer_confirmed": "धन्यवाद! ऑर्डर पक्का हुआ: {qty} {product}, {price} प्रति पीस। काम शुरू होते ही बताएँगे।",
    "nego_concede_buyer": "समझ सकती हूँ। एक थैले में सामान {m} और दीदियों की मज़दूरी {l} लगती है, इसलिए {old} रखा था। आपके लिए {price} प्रति पीस कर सकती हूँ, कुल {total}। मंज़ूर हो तो 'हाँ' बोलिए, या अपना दाम बताइए।",
    "nego_counter_buyer": "आपने {offer} कहा। इतने में दीदियों की मेहनत पूरी नहीं निकलेगी। बीच का दाम {price} प्रति पीस कर देती हूँ, कुल {total}। मंज़ूर हो तो 'हाँ' बोलिए।",
    "nego_floor_buyer": "यह हमारा सबसे कम दाम है: {price} प्रति पीस, कुल {total}। इससे कम में दीदियों की मज़दूरी नहीं निकलेगी। मंज़ूर हो तो 'हाँ' बोलिए, या अपना दाम बताइए, मैं दीदी से पूछ लूँगी।",
    "nego_below_floor_buyer": "{offer} में दीदियों की मज़दूरी नहीं निकलेगी। सबसे कम {price} प्रति पीस हो सकता है, कुल {total}। मैं लीडर दीदी से भी पूछ रही हूँ। मंज़ूर हो तो 'हाँ' बोलिए।",
    "nego_leader_price_buyer": "समूह की लीडर दीदी ने आपके लिए दाम {price} प्रति पीस कर दिया है, कुल {total}। मंज़ूर हो तो 'हाँ' बोलिए।",
    "buyer_declined_ack": "ठीक है, कोई बात नहीं। ज़रूरत हो तो फिर बताइए।",
    "status_buyer": "आपका ऑर्डर: {qty} {product}, {pct}% तैयार। डिलीवरी {deadline} तक।",
    "no_order_buyer": "अभी आपका कोई चालू ऑर्डर नहीं है। नया ऑर्डर बताइए: क्या, कितने, कब तक।",
    "extension_to_buyer": "{group}: एक दीदी की तबियत ख़राब होने से {extra} दिन की देरी हो सकती है। नई तारीख {new_deadline}। मंज़ूर हो तो 'हाँ' बोलिए।",
    "extension_to_buyer_capacity": "{group}: {qty} {product} अच्छी क्वालिटी में बनाने के लिए {extra} दिन और चाहिए। नई तारीख {new_deadline}। मंज़ूर हो तो 'हाँ' बोलिए।",
    "extension_buyer_ack": "धन्यवाद! नई तारीख {new_deadline} लिख ली।",
    "invoice_to_buyer": "{group}: {qty} {product} भेज दिए। बिल {amount}: {invoice}  भुगतान लिंक: {link}  (TEST MODE, असली पैसा नहीं)",
    "payment_reminder_buyer": "नमस्ते! {amount} का भुगतान बाकी है: {link}  (TEST MODE, असली पैसा नहीं)",
    "payment_thanks_buyer": "{amount} मिल गए, धन्यवाद! (TEST MODE, असली पैसा नहीं)",
    "delivery_thanks_buyer": "धन्यवाद! आपकी पुष्टि लिख ली।",
    # leader: quote and split
    "quote_to_leader": "{buyer} ने {qty} {product} माँगे हैं। सामान {m}, मज़दूरी {l}, बाकी ख़र्च {o}, यानी सही दाम {price} प्रति पीस। पहले आप {old} लेती थीं।{loss} ख़रीदार मोलभाव करें तो मैं {floor} से नीचे नहीं जाऊँगी। यही दाम भेजूँ? 'हाँ' बोलिए।",
    "loss_warning": " आप घाटे में बेच रही थीं।",
    "counter_to_leader": "{buyer} {offer} प्रति पीस देना चाहते हैं। इसमें मार्जिन {margin}% है।{below} मान लूँ? 'हाँ' या 'नहीं' बोलिए।",
    "below_cost": " ये लागत से कम है!",
    "quote_rejected_leader": "ठीक है, दाम नहीं भेजा। डैशबोर्ड से नया दाम बना सकती हैं।",
    "nego_concede_leader": "{buyer} को {old} ज़्यादा लगा। मैंने मोलभाव करके {new} बताया (हमारा सबसे कम {floor})।",
    "nego_counter_leader": "{buyer} ने {offer} कहा। मैंने बीच का दाम {new} बताया (हमारा सबसे कम {floor})।",
    "nego_floor_leader": "{buyer} अभी भी नहीं माने। मैंने सबसे कम दाम {floor} बताया है। आप कोई और दाम देना चाहें तो लिखिए, जैसे '68 रुपये'। ख़रीदार को कुछ कहना हो तो वह भी लिख दीजिए, मैं भेज दूँगी।",
    "nego_below_floor_leader": "{buyer} {offer} कह रहे हैं, जो हमारे सबसे कम दाम {floor} से नीचे है।{loss} मैंने {floor} बताया। आप कम करना चाहें तो दाम लिखिए, जैसे '68 रुपये'।",
    "nego_leader_price_ack": "ठीक है, {buyer} को आपका दाम {price} भेज दिया।",
    "relay_to_buyer": "समूह की लीडर दीदी का संदेश: {text}",
    "relay_to_leader": "{buyer} का संदेश: {text}",
    "relay_sent": "भेज दिया।",
    "buyer_declined_leader": "{buyer} ने दाम नहीं माना। ऑर्डर बंद किया।",
    "buyer_accepted_leader": "{buyer} ने {price} पर ऑर्डर पक्का किया। अब सबसे रोज़ की क्षमता पूछ रही हूँ।",
    "split_to_leader": "{qty} {product} का बँटवारा तैयार, {days} दिन में: {lines}।{warn} हर दीदी को भेजूँ? 'हाँ' बोलिए।",
    "split_warn": " ध्यान दें: ख़रीदार की तारीख तक समय कम है, इसलिए सबके रोज़ के पीस थोड़े ज़्यादा रखे हैं ताकि पूरा काम {days} दिन में, तारीख से पहले हो जाए।",
    "split_rejected_leader": "ठीक है, बँटवारा नहीं भेजा। डैशबोर्ड पर बदलकर फिर भेजिए, या बोलिए जैसे 'सुनीता को 10 कम'।",
    "split_edited_leader": "बदल दिया: {lines}। अब भेजूँ? 'हाँ' बोलिए।",
    "production_started_leader": "सबने काम मंज़ूर कर लिया। काम शुरू! रोज़ शाम 7 बजे गिनती लूँगी।",
    # members: capacity and tasks
    "capacity_ask": "{name} दीदी, नया ऑर्डर: {qty} {product}। इस हफ्ते रोज़ कितने बना सकती हैं? बस गिनती बोलिए।",
    "capacity_ack": "ठीक है, रोज़ {qty} पीस लिख लिया।",
    "task_offer": "नमस्ते {name} दीदी! नया ऑर्डर: {product}। आपके हिस्से {qty} पीस, {due} तक, रोज़ {daily} पीस। मंज़ूर हो तो 'हाँ' बोलिए।",
    "task_accepted_ack": "धन्यवाद {name} दीदी! रोज़ शाम 7 बजे गिनती पूछूँगी।",
    "task_declined_ack": "कोई बात नहीं, {name} दीदी। आपका हिस्सा किसी और को दे रही हूँ।",
    "accept_reminder": "{name} दीदी, आपका काम: {qty} पीस, {due} तक। मंज़ूर है? 'हाँ' या 'नहीं' बोलिए।",
    "no_accept_leader": "{name} दीदी ने 12 घंटे में काम मंज़ूर नहीं किया। उनके {qty} पीस दूसरों से पूछ रही हूँ।",
    "declined_leader": "{name} दीदी ने इस बार मना किया। उनके {qty} पीस दूसरों से पूछ रही हूँ।",
    # daily tracking
    "checkin": "{name} दीदी, आज {product} के कितने पीस बने? बस गिनती बोल दीजिए।",
    "checkin_reminder": "{name} दीदी, कल की गिनती नहीं मिली। कल कितने पीस बने थे?",
    "progress_ack": "ठीक है, आज के {qty} जुड़ गए। आपके {assigned} में से {done} हो गए।",
    "progress_done": "शाबाश {name} दीदी! आपके सारे {assigned} पीस पूरे हो गए। एक तैयार पीस की फ़ोटो भेज दीजिए।",
    "progress_over": "आपके {assigned} पीस पहले ही पूरे हैं, ज़्यादा गिनती नहीं जोड़ी।",
    "confirm_qty": "{qty} पीस, सही है? 'हाँ' या 'नहीं' बोलिए।",
    "confirm_qty_again": "ठीक है, गिनती दोबारा बोलिए।",
    "missed_checkins_leader": "{name} दीदी ने 2 दिन से गिनती नहीं बताई। एक बार फ़ोन कर लीजिए।",
    "behind_nudge": "{name} दीदी, आप लक्ष्य से थोड़ा पीछे हैं: {done} बने, अब तक {expected} होने थे। कोई दिक्कत हो तो बताइए।",
    "behind_leader": "{name} दीदी {pct}% पीछे हैं ({done}/{expected})। ज़रूरत हो तो उनके पीस दूसरों को दे सकती हूँ।",
    "no_active_task": "अभी आपके पास कोई चालू काम नहीं है, {name} दीदी।",
    "material_issue_leader": "{name} दीदी का {item} ख़त्म हो गया है। सामान भिजवा दीजिए।",
    "material_issue_ack": "ठीक है, लीडर दीदी को बता दिया।",
    # recovery
    "unavailable_ack": "अपना ध्यान रखिए, {name} दीदी। {days} दिन का आपका काम दूसरी दीदियों में बाँट रही हूँ, ताकि ऑर्डर समय पर पूरा हो।",
    "unavailable_keep": "{name} दीदी, लौटकर आपके {keep} पीस बचे रहेंगे, रोज़ {daily} बनाइए।",
    "catchup_member": "{name} दीदी, ख़रीदार की तारीख पर पूरा करने के लिए अब आपके रोज़ {daily} पीस हैं ({left} बाकी)। हो सके तो थोड़ा ज़्यादा समय दीजिए।",
    "catchup_leader": "काम थोड़ा पीछे था, इसलिए फिर से बाँटा: {moved} पीस दूसरी दीदियों को दिए, {n} दीदियों का रोज़ का लक्ष्य बढ़ाया। ऑर्डर {deadline} तक पूरा होगा।",
    "realloc_ask": "{name} दीदी, {other} दीदी इस बार पूरा नहीं कर पाएँगी। क्या आप {qty} पीस और ले सकती हैं? इससे लगभग {amount} ज़्यादा बनेंगे। 'हाँ' या 'नहीं' बोलिए।",
    "realloc_accept_ack": "धन्यवाद {name} दीदी! अब आपके कुल {assigned} पीस हैं, रोज़ {daily}।",
    "realloc_decline_ack": "कोई बात नहीं, {name} दीदी।",
    "realloc_leader": "{other} दीदी {days} दिन काम नहीं कर पाएँगी। उनके {qty} पीस: {lines} ने ले लिए।",
    "realloc_unplaced_leader": "{qty} पीस अभी किसी ने नहीं लिए। किसी दीदी से बात कर लीजिए या खुद ले लीजिए, ताकि ऑर्डर समय पर पूरा हो।",
    "extension_to_leader": "समय पर पूरा होना मुश्किल है: {remaining} पीस बाकी, {days_left} दिन बचे। ख़रीदार से {extra} दिन और माँगूँ? 'हाँ' बोलिए।",
    "extension_rejected_leader": "ठीक है, ख़रीदार से समय नहीं माँगा।",
    "extension_buyer_ok_leader": "ख़रीदार ने नई तारीख {new_deadline} मान ली।",
    "extension_buyer_no_leader": "ख़रीदार ने देरी नहीं मानी। तारीख {deadline} ही है।",
    # quality
    "qc_received": "फ़ोटो मिल गई, जाँच हो रही है।",
    "qc_pass_member": "फ़ोटो ठीक लगी, धन्यवाद {name} दीदी! (AI सुझाव)",
    "qc_flag_leader": "{name} दीदी के {product_one} की फ़ोटो में {reason} दिख रहा है। (AI सुझाव, अंतिम फ़ैसला लीडर का) दोबारा बनवाना है? 'हाँ' या 'नहीं' बोलिए।",
    "qc_second_flag_leader": "{name} दीदी के {product_one} में फिर से कमी दिखी: {reason}। आप ख़ुद देख लीजिए। दोबारा बनवाना है? 'हाँ' या 'नहीं' बोलिए।",
    "qc_waiting_member": "फ़ोटो लीडर दीदी को दिखा दी है। उनके फ़ैसले का इंतज़ार कीजिए।",
    "rework_member": "{name} दीदी, फ़ोटो में {reason} दिखा। कृपया ठीक करके नई फ़ोटो भेजिए।",
    "qc_accepted_member": "लीडर दीदी ने आपका काम पास किया।",
    "qc_decision_ack": "ठीक है, लिख लिया।",
    # dispatch and payment
    "dispatch_ask_leader": "सारे {qty} पीस बन गए! पास हुए पीस: {accepted}।{rework} माल भेजकर बिल बनाऊँ? 'हाँ' बोलिए।",
    "dispatch_rework_note": " {n} दीदी का रीवर्क बाकी है।",
    "dispatched_leader": "बिल ख़रीदार को भेज दिया: {amount}। भुगतान आते ही बताऊँगी।",
    "payment_escalate_leader": "ख़रीदार ने 7 दिन से {amount} का भुगतान नहीं किया। आप एक बार बात कर लीजिए।",
    "payment_received_leader": "{amount} मिल गए! अब सबका हिस्सा तय करती हूँ।",
    # payout
    "payout_to_leader": "ऑर्डर का {P} आया। सामान {M}, ख़र्च {E}, समूह फंड {F}। दीदियों में {L} बँटेगा। हर दीदी का हिस्सा सुनिए: {lines}। मंज़ूर है तो 'हाँ' बोलिए।",
    "payout_to_member": "ऑर्डर का {P} आया, दीदियों में {L} बँटेगा। आपका हिस्सा {amount} ({n} पीस)। मंज़ूर है तो 'हाँ' बोलिए।",
    "vote_ack": "आपका '{vote}' दर्ज हुआ। अभी तक: लीडर {leader}, सदस्य {members}/{needed}।",
    "payout_member_no_leader": "{name} दीदी ने बँटवारे पर 'नहीं' कहा। एक बार बात कर लीजिए।",
    "payout_rejected_leader": "ठीक है, भुगतान रोक दिया। डैशबोर्ड पर देखकर फिर से भेजिए।",
    "statement": "{name} दीदी, इस ऑर्डर में आपके {n} पीस पास हुए। आपका हिस्सा {amount}। पैसा भेजा गया (SIMULATED PAYOUT, डेमो, असली पैसा नहीं)।",
    "closed_leader": "ऑर्डर पूरा हुआ! सबका पैसा भेजा गया (SIMULATED PAYOUT)। समूह फंड में {F} जुड़े।",
    # leader rates each photo, 1-5 stars
    "qc_rate_leader": "{again}{name} दीदी ने {product_one} की फ़ोटो भेजी है। {ai} आप कितने स्टार देंगी? 1 से 5 बोलिए या बटन दबाइए (1-2 स्टार = दोबारा बनवाना)।",
    "qc_again": "दोबारा भेजी गई फ़ोटो: ",
    "qc_ai_pass": "AI सुझाव: काम अच्छा लग रहा है, 5 स्टार।",
    "qc_ai_review": "AI सुझाव: {reason}, 4 स्टार।",
    "qc_ai_flag": "AI सुझाव: {reason} दिख रहा है, 2 स्टार।",
    "qc_ai_none": "AI जाँच अभी नहीं हो पाई, आप ख़ुद देख लीजिए (12 घंटे में जवाब न मिला तो 4 स्टार मान लूँगी)।",
    "qc_stars_ack": "ठीक है, {name} दीदी को {stars} स्टार दिए।",
    "qc_stars_default_leader": "12 घंटे में स्टार नहीं मिले और AI जाँच भी नहीं हो पाई, इसलिए {name} दीदी की फ़ोटो को {stars} स्टार (पास) मान लिया।",
    "qc_stars_auto_leader": "12 घंटे में स्टार नहीं मिले, इसलिए {name} दीदी की फ़ोटो को AI सुझाव वाले {stars} स्टार दिए।",
    "qc_stars_member": "लीडर दीदी ने आपके काम को {stars}/5 स्टार दिए! {praise}",
    "qc_stars_rework_member": "{name} दीदी, लीडर दीदी ने इस पीस को {stars}/5 स्टार दिए: {reason}। कृपया ठीक करके नई फ़ोटो भेजिए।",
    "praise_5": "शाबाश, बहुत बढ़िया काम!",
    "praise_4": "बहुत अच्छा काम!",
    "praise_3": "ठीक है, अगली बार और अच्छा कीजिए।",
    # leader rates every didi at the end of an order, one by one
    "star_intro_leader": "ऑर्डर पूरा हुआ! अब हर दीदी को उसके काम के लिए 1 से 5 स्टार दीजिए, एक-एक करके ({n} दीदी)। सुझाव उनके समय और गुणवत्ता के हिसाब से है।",
    "star_ask_leader": "({i}/{n}) {name} दीदी: {done} पीस, {on_time} समय पर। सुझाव: {suggested} स्टार। आप कितने स्टार देंगी?",
    "star_ack_leader": "ठीक है, {name} दीदी को {stars} स्टार।",
    "star_member": "{name} दीदी, लीडर दीदी ने इस ऑर्डर के काम के लिए आपको {stars}/5 स्टार दिए! {praise}",
    "star_timeout_leader": "बाकी {n} दीदी को सुझाव वाले स्टार दे दिए (12 घंटे में जवाब नहीं आया)।",
    # star didi rating (recognition only, never changes pay)
    "rating_member": "{name} दीदी, आपकी रेटिंग {score}/5: गुणवत्ता {q}, समय पर {t}, पास हुए पीस {p}। {tip}",
    "rating_tip_star": "शाबाश! आप हमारी स्टार दीदी हैं।",
    "rating_tip_good": "बहुत बढ़िया काम, ऐसे ही करती रहिए!",
    "rating_tip_quality": "फ़ोटो भेजने से पहले सिलाई और हैंडल एक बार जाँच लीजिए, रेटिंग और बढ़ेगी।",
    "rating_tip_timing": "रोज़ का टारगेट पूरा कीजिए, रेटिंग और बढ़ेगी।",
    "rating_tip_perfection": "हर पीस ध्यान से पूरा कीजिए ताकि सब पास हों, रेटिंग और बढ़ेगी।",
    "rating_stars_line": "इस बार की स्टार दीदी: {names}।",
    "rating_leader": "इस बार की स्टार दीदी: {names}। समूह की बैठक में इन्हें बधाई दीजिए! पूरी रैंकिंग 'स्टार दीदी' पेज पर है।",
    # on-demand
    "statement_active": "{name} दीदी, इस ऑर्डर में आपके {assigned} में से {done} पीस बने। अनुमानित हिस्सा {estimate}। अब तक की कुल कमाई {total}।",
    "statement_idle": "{name} दीदी, पिछले ऑर्डर में आपके {n} पीस पास हुए, हिस्सा {amount}। अब तक की कुल कमाई {total}।",
    "statement_none": "{name} दीदी, अभी आपका कोई हिसाब नहीं है।",
    "status_leader": "{product}: {done}/{qty} पीस ({pct}%)। {risk}",
    "status_leader_none": "अभी कोई चालू ऑर्डर नहीं है।",
    "risk_ok": "सब समय पर है।",
    "risk_some": "ध्यान दें: {n} दीदी पीछे हैं।",
    "forward_to_leader": "{name} दीदी का संदेश: \"{text}\"",
    "forwarded_ack": "आपका संदेश लीडर दीदी को भेज दिया।",
    "not_understood": "माफ़ कीजिए, समझ नहीं आया। 'हाँ', 'नहीं' या गिनती बोलिए, या बटन दबाइए।",
    "voice_failed": "आवाज़ साफ़ नहीं आई। कृपया दोबारा बोलिए या बटन दबाइए।",
    "operator_progress_confirm": "जनAI कैफ़े से आपके {qty} पीस दर्ज किए गए। सही है? 'हाँ' या 'नहीं' बोलिए।",
    "operator_progress_ok": "धन्यवाद, पक्का कर दिया।",
    "operator_progress_undo": "ठीक है, वो {qty} पीस हटा दिए। सही गिनती बोलिए।",
    "left_group": "आपका नाम और नंबर हटा दिया गया। आपका पुराना हिसाब समूह के खाते में रहेगा।",
}

MONTHS_HI = ["जनवरी", "फ़रवरी", "मार्च", "अप्रैल", "मई", "जून", "जुलाई", "अगस्त", "सितंबर", "अक्टूबर", "नवंबर", "दिसंबर"]


def render(key: str, **params) -> str:
    return T[key].format(**params)


def hi_date(d: date | datetime | None) -> str:
    if d is None:
        return "—"
    return f"{d.day} {MONTHS_HI[d.month - 1]}"


def join_hi(items: list[str]) -> str:
    items = [i for i in items if i]
    if len(items) <= 1:
        return "".join(items)
    return ", ".join(items[:-1]) + " और " + items[-1]
