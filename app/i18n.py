"""Server-side Kiswahili text. The code keeps its messages in English; this map
translates the ones a farmer can see. Anything not in the map is returned as is.

NOTE: these Kiswahili strings were written by an AI and MUST be reviewed by a
fluent Kiswahili speaker (ideally an agricultural extension officer) before the
app is used with farmers.
"""
SW_MAP = {
    # caution / disclaimer (full text kept in sync with pipeline.DISCLAIMER / SHORT_CAUTION)
    "AI can make mistakes. CropGuard is only meant to give you a first look at what may be wrong. "
    "Before you apply any pest or disease control, call or visit a crop pathologist, an agriculturalist "
    "or a trusted agrovet to confirm the problem and the right treatment, and always follow product "
    "labels and safety instructions.":
        "AI inaweza kukosea. CropGuard imekusudiwa tu kukupa wazo la awali kuhusu tatizo linaloweza kuwepo. "
        "Kabla ya kutumia dawa yoyote ya kudhibiti wadudu au magonjwa, piga simu au mtembelee mtaalamu wa "
        "magonjwa ya mimea, mtaalamu wa kilimo au muuzaji wa pembejeo (agrovet) unayemwamini ili kuthibitisha "
        "tatizo na matibabu sahihi, na kila mara fuata maelekezo na tahadhari za usalama kwenye lebo ya bidhaa.",
    "AI can make mistakes. Before applying any pest or disease control, talk to a crop pathologist, "
    "an agriculturalist or your agrovet.":
        "AI inaweza kukosea. Kabla ya kutumia dawa yoyote ya kudhibiti wadudu au magonjwa, zungumza na "
        "mtaalamu wa magonjwa ya mimea, mtaalamu wa kilimo au muuzaji wa pembejeo (agrovet).",
    # identification reasons
    "The photo is unclear, shows something unsupported, or does not clearly match a supported condition.":
        "Picha haiko wazi, inaonyesha kitu kisichoungwa mkono, au haifanani wazi na tatizo lolote linalotambuliwa.",
    "Repeated analyses of the photo disagreed.": "Uchambuzi wa picha uliorudiwa ulitoa majibu tofauti.",
    "The match is not certain enough to be reported as identified.":
        "Mfanano haujafikia kiwango cha uhakika cha kutambuliwa kikamilifu.",
    # image errors
    "The file is empty.": "Faili ni tupu.",
    "The image is too large (limit 6 MB).": "Picha ni kubwa mno (kikomo ni MB 6).",
    "That file is not a valid image. Please upload a JPG or PNG photo.":
        "Faili hiyo si picha halali. Tafadhali pakia picha ya JPG au PNG.",
    # service errors
    "The AI service took too long to respond. Please try again.":
        "Huduma ya AI imechukua muda mrefu kujibu. Tafadhali jaribu tena.",
    "Could not reach the AI service. Check your internet connection and try again.":
        "Haikuweza kufikia huduma ya AI. Angalia muunganisho wako wa intaneti na ujaribu tena.",
    "The AI service is busy right now. Please try again in a minute.":
        "Huduma ya AI ina shughuli nyingi sasa. Tafadhali jaribu tena baada ya dakika moja.",
    "The AI service rejected the request (check the API key and model name).":
        "Huduma ya AI imekataa ombi (angalia ufunguo wa API na jina la modeli).",
    "The AI service is unavailable right now. Please try again later.":
        "Huduma ya AI haipatikani sasa. Tafadhali jaribu tena baadaye.",
    "The AI service returned an answer that could not be read. Please try again.":
        "Huduma ya AI imerudisha jibu lisilosomeka. Tafadhali jaribu tena.",
    # API errors
    "Too many requests. Please wait a minute and try again.":
        "Maombi ni mengi mno. Tafadhali subiri dakika moja kisha ujaribu tena.",
    "Unsupported crop.": "Zao hili halitumiki.",
    "Please type your question.": "Tafadhali andika swali lako.",
    "Please keep your question under 500 characters.": "Tafadhali weka swali lako chini ya herufi 500.",
    "Too many items to translate.": "Vipengee ni vingi mno kutafsiri.",
    # ask messages
    "CropGuard has no verified information on that question yet. Please ask an extension officer, "
    "a crop pathologist or your agrovet.":
        "CropGuard haina taarifa iliyothibitishwa kuhusu swali hilo bado. Tafadhali muulize afisa ugani, "
        "mtaalamu wa magonjwa ya mimea au muuzaji wa pembejeo (agrovet).",
    "Demo mode: no AI answer was written. These are the most relevant passages from the library.":
        "Hali ya majaribio: hakuna jibu la AI lililoandikwa. Haya ni maandishi yanayohusiana zaidi kutoka kwenye maktaba.",
    "Demo mode: the library has nothing on this question, and answers from AI knowledge need an API key.":
        "Hali ya majaribio: maktaba haina chochote kuhusu swali hili, na majibu kutoka kwenye maarifa ya AI "
        "yanahitaji ufunguo wa API.",
    "CropGuard can only help with farming questions. Try asking about crops, pests, diseases, soil, "
    "harvesting or storage.":
        "CropGuard inaweza kusaidia maswali ya kilimo pekee. Jaribu kuuliza kuhusu mazao, wadudu, magonjwa, "
        "udongo, uvunaji au uhifadhi.",
}


def norm(lang) -> str:
    return "sw" if str(lang or "").lower().startswith("sw") else "en"


def tr(text, lang):
    """Return the Kiswahili version of a known server message, else the text unchanged."""
    if text is None or norm(lang) != "sw":
        return text
    return SW_MAP.get(text, text)


def language_name(lang) -> str:
    return "Kiswahili" if norm(lang) == "sw" else "English"
