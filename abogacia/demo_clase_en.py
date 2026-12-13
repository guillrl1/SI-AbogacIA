"""Traducción al inglés, escrita a mano, del caso de la presentación (``abogacia/demo_clase.py``).

La interfaz traduce al pintar y guarda cada traducción en una caché por texto. Para este caso la caché se rellena con
``TRADUCCIONES`` al elegirlo, así que en inglés no se llama a ningún traductor y la demostración funciona sin internet ni
Ollama. Las claves se toman de los propios objetos del caso (no se reescriben), y un test comprueba que no falta ningún texto.
Los identificadores (E1, art_242...), cifras, fechas y horas se dejan igual, como exige el traductor automático.
"""

from __future__ import annotations

import re

from abogacia import demo_clase as dc

TRADUCCIONES: dict[str, str] = {}


def _par(es: str, en: str) -> None:
    TRADUCCIONES[es] = en


def parrafos(texto: str) -> list[str]:
    """Igual que en la interfaz: párrafos separados por línea en blanco, con los saltos internos deshechos."""
    return [" ".join(p.split()) for p in re.split(r"\n\s*\n", texto or "") if p.strip()]


# --- Expediente (un texto por párrafo) ------------------------------------------------------

EXPEDIENTE_EN = [
    "CRIMINAL COURT NO. 2 Summary proceedings 412/2026, arising from preliminary proceedings 1873/2026 of Investigating "
    "Court No. 5 Defendant: Mr I. M. R. Offence: robbery with violence or intimidation against persons (arts. 237 and 242 "
    "of the Spanish Criminal Code)",
    "Folio 1. Police report. On 8 November 2026, at 23:52, a patrol is called to calle Alfareros, at the height of number "
    "40, where Ms M. S. P. states that she has just been attacked by a man who threatened her with a metal object and took "
    "her handbag. In the handbag she was carrying her mobile phone and a wallet with 85 euros in cash. The perpetrator fled "
    "on an electric scooter towards avenida del Puerto.",
    "Folio 2. Statement of the victim, Ms M. S. P. She states that, at around 23:45, as she was walking home, a man in a "
    "dark hood came up behind her, showed her a metal object that looked like a knife and said to her «give me the bag or "
    "I'll stab you». Frightened, she handed over the bag without resisting. She describes the perpetrator as a young man, "
    "of slim build and about 1,80 metres tall, wearing a black jacket with a reflective stripe on the left sleeve. She adds "
    "that she could not see the blade of the object clearly because it was dark and that the man did not touch her.",
    "Folio 3. Report on the footage from the security camera of the pharmacy at number 46, calle Alfareros. At 23:47 a man "
    "is seen riding an electric scooter at high speed, with a woman's handbag hanging from his arm and a dark jacket with "
    "a reflective stripe on the sleeve. The hood and the poor lighting make it impossible to make out his face. No object "
    "can be seen in his hands.",
    "Folio 4. Phone location report. The victim gives the officers access to her phone's location app. At 00:20 on 9 "
    "November 2026 the device is located in the building at calle Tejares, number 12, 1,2 kilometres from the scene. At "
    "00:34 the signal is lost. The officers establish that the defendant, Mr I. M. R., lives in flat 3.º B of that building.",
    "Folio 5. Record of entry and search. With the authorisation of Investigating Court No. 5, on 9 November 2026, at "
    "11:30, the defendant's home at calle Tejares, number 12, 3.º B is searched. The following are seized: the victim's "
    "mobile phone, switched off and without its SIM card, inside a bedroom drawer; a black jacket with a reflective stripe "
    "on the left sleeve; and a grey electric scooter. No knife is found, nor the handbag, the wallet or the money.",
    "Folio 6. Expert fingerprint report. Two usable fingerprints are developed on the case of the seized phone. Both "
    "belong to the index finger and the thumb of the defendant's right hand. No fingerprints of third parties are found.",
    "Folio 7. Identification parade. On 10 November 2026, before Investigating Court No. 5, the victim views a line-up of "
    "five people of similar physical appearance. She points to the defendant and states that she recognises him «fairly "
    "confidently, by his build and his voice», although she specifies that «I didn't see his whole face because he had "
    "his hood up».",
    "Folio 8. Statement of the defendant, Mr I. M. R. He denies the facts. He says that that night he was at home with a "
    "friend playing video games and that, at around 00:05, he went down to a nearby park, where a man he did not know "
    "sold him the phone for 50 euros. He admits that the jacket and the scooter are his, but says they are very common in "
    "the neighbourhood. He cannot explain why the phone was switched off and without its SIM card.",
    "Folio 9. Statement of the witness Mr R. F. G., a friend of the defendant. He confirms that he was at the defendant's "
    "home playing video games that night, but that he left «at around half past eleven», so he does not know what the "
    "defendant did afterwards.",
    "Folio 10. Medical report. The victim is seen at the health centre at 00:40 for an anxiety attack. She has no physical "
    "injuries.",
    "Folio 11. Documents. Purchase invoice for the seized phone, dated March 2026, for 620 euros. Certificate from the "
    "Central Criminal Records Register: the defendant has no criminal record.",
]

for _es, _en in zip(parrafos(dc.EXPEDIENTE), EXPEDIENTE_EN, strict=True):
    _par(_es, _en)

# --- Perito -----------------------------------------------------------------------------------

for _es, _en in zip(dc.INFORME_PERICIAL.hechos, [
    "On 8 November 2026, at around 23:45, a hooded man threatened the victim in calle Alfareros with a metal object and "
    "took her handbag, with her mobile phone and 85 euros.",
    "The perpetrator fled on an electric scooter; at 00:20 the phone appears in the building where the defendant lives.",
    "On 9 November the phone, switched off and without a SIM, a jacket like the one described and an electric scooter are "
    "found at the defendant's home; no knife is found.",
    "The defendant denies the facts and claims that he bought the phone from a stranger.",
], strict=True):
    _par(_es, _en)

_EVIDENCIAS_EN = {  # id: (descripción, cita)
    "E1": ("The victim says that a hooded man showed her a metal object that looked like a knife, threatened her and took "
           "her handbag without touching her.",
           "showed her a metal object that looked like a knife and said to her «give me the bag or I'll stab you»"),
    "E2": ("She describes the perpetrator as a young, slim man, about 1,80 metres tall, with a black jacket and a "
           "reflective stripe on the left sleeve; she did not see the blade of the object clearly.",
           "a black jacket with a reflective stripe on the left sleeve"),
    "E3": ("The pharmacy camera records at 23:47 a man on a scooter with a woman's handbag and a jacket with a reflective "
           "stripe; neither his face nor any object in his hands can be made out.",
           "The hood and the poor lighting make it impossible to make out his face"),
    "E4": ("At 00:20 on 9 November the app places the phone in the building where the defendant lives, 1,2 kilometres "
           "from the scene.",
           "the device is located in the building at calle Tejares, number 12"),
    "E5": ("The search yields the victim's phone, switched off and without a SIM, a black jacket with a reflective stripe "
           "and an electric scooter; the knife, the handbag and the money are not found.",
           "No knife is found, nor the handbag, the wallet or the money"),
    "E6": ("The two usable fingerprints on the phone case belong to the defendant; there are no fingerprints of third "
           "parties.",
           "Both belong to the index finger and the thumb of the defendant's right hand"),
    "E7": ("At the identification parade, the victim points to the defendant by his build and voice, although she did not "
           "see his whole face.",
           "she recognises him without any doubt by his build and his voice"),
    "E8": ("The defendant denies the facts and says he bought the phone for 50 euros from a stranger at around 00:05; he "
           "does not explain why it was switched off and without a SIM.",
           "a man he did not know sold him the phone for 50 euros"),
    "E9": ("The defendant's friend confirms that he was with him that night, but left at around half past eleven.",
           "he left «at around half past eleven», so he does not know what the defendant did afterwards"),
    "E10": ("The victim suffers an anxiety attack; she has no physical injuries.",
            "She has no physical injuries"),
    "E11": ("Invoice for the phone for 620 euros; the defendant has no criminal record.",
            "the defendant has no criminal record"),
}
for _ev in dc.INFORME_PERICIAL.evidencias:
    _desc, _cita = _EVIDENCIAS_EN[_ev.id]
    _par(_ev.descripcion, _desc)
    _par(_ev.cita, _cita)
    _par(_ev.fuente, _ev.fuente)  # «folio N» se deja igual en inglés jurídico

_par(dc.INFORME_PERICIAL.avisos[0],
     "Evidence 7 (folio 7): the quotation «she recognises him without any doubt by his build and his voice» does not appear "
     "verbatim in that folio. Copy an exact passage from the folio, without changing words or figures.")

# --- Partes -----------------------------------------------------------------------------------

for _es, _en in (
    (dc._PRETENSION_FISCAL,
     "Conviction for an offence of robbery with violence or intimidation against persons (arts. 237 and 242.1 CP), with "
     "the aggravated form for the use of weapons or other dangerous means (art. 242.3 CP)."),
    (dc._PENA_FISCAL,
     "4 years' imprisonment, special disqualification from standing for public office for the duration of the sentence "
     "and compensation to the victim of 85 euros"),
    (dc._PRETENSION_DEFENSA,
     "Acquittal for lack of sufficient incriminating evidence of perpetration; in the alternative, that the lesser "
     "seriousness of the intimidation be taken into account (art. 242.4 CP)."),
    (dc._PENA_DEFENSA, "In the alternative, 1 year's imprisonment"),
    (dc._F_INTIMIDACION.texto,
     "The defendant took the victim's handbag with intent to profit and overcame her will with the threat «give me the bag "
     "or I'll stab you»: this is robbery with intimidation against persons."),
    (dc._F_INDICIOS.texto,
     "Perpetration follows from evidence that all points in the same direction: the jacket with a reflective stripe "
     "described by the victim and recorded by the camera turns up at his home together with the scooter, and the phone is "
     "located in his building 35 minutes after the events."),
    (dc._F_TELEFONO.texto,
     "The phone was in his bedroom, switched off and without its SIM card, and with his fingerprints on the case: that is "
     "the behaviour of someone who wants to avoid it being located, not that of a good-faith buyer."),
    (dc._F_VECINO.texto,
     "A neighbour saw the defendant enter the building with a woman's handbag shortly after the events."),
    (dc._F_RUEDA.texto,
     "The victim recognised him at the identification parade by his build and his voice, which reinforces the other "
     "evidence."),
    (dc._F_ARMA.texto,
     "The perpetrator displayed a metal object that looked like a knife, a dangerous means that requires the penalty to "
     "be imposed in its upper half."),
    (dc._F_CIVIL.texto, "The defendant must compensate the victim for the 85 euros that have not been recovered."),
    (dc.REPLICA_FISCAL.texto,
     "The purchase from a stranger does not hold up: nobody buys a phone for 50 euros at midnight without wondering where "
     "it comes from, and the defendant himself does not explain why he switched it off and removed the SIM card."),
    (dc._D_ROSTRO.texto,
     "Nobody has seen the perpetrator's face: the victim admits that she did not see his whole face and the camera does not "
     "make it possible to make out his features."),
    (dc._D_COMUNES.texto,
     "A black jacket and an electric scooter are common items that do not make it possible to single anyone out."),
    (dc._D_COMPRA.texto,
     "The defendant explains how he came to have the phone: he bought it from a stranger after the time of the events, "
     "which is consistent with the location data and with his fingerprints on the case."),
    (dc._D_AMIGO.texto, "His friend confirms that he was at home with him that night."),
    (dc._D_NAVAJA.texto,
     "No knife has been found and the victim did not see the blade clearly: the aggravated form for the use of weapons "
     "cannot be applied."),
    (dc._D_MENOR.texto,
     "The intimidation was of little seriousness: there was no physical contact and no injuries, so the penalty one degree "
     "lower is appropriate."),
    (dc._D_OTRO.texto, "A witness saw another man with a similar jacket in the park that same night."),
    (dc._D_OTRO_2.texto,
     "That same night, a witness saw another man with a similar jacket in the park, which opens a reasonable alternative "
     "as to who the perpetrator was."),
    (dc.REPLICA_DEFENSA.texto,
     "The fingerprints on the case prove, at most, that the defendant had the phone, not that he stole it: they fit his "
     "account of the purchase."),
):
    _par(_es, _en)

for _es, _en in zip(dc.CONSULTAS_FISCAL + dc.CONSULTAS_DEFENSA, [
    "robbery with violence or intimidation against persons",
    "use of weapons or other dangerous means in robbery",
    "civil liability arising from the offence",
    "lesser seriousness of the violence or intimidation in robbery",
    "presumption of innocence and circumstantial evidence",
    "mitigating circumstances of criminal liability",
], strict=True):
    _par(_es, _en)

# --- Juez -------------------------------------------------------------------------------------

_s = dc.SENTENCIA
_par(_s.pena_impuesta,
     "2 years and 6 months' imprisonment, with the accessory penalty of special disqualification from standing for public "
     "office for the duration of the sentence, and compensation to the victim of 85 euros")

for _h, _en in zip(_s.hechos_probados, [
    "At around 23:45 on 8 November 2026, in calle Alfareros, the defendant came up behind Ms M. S. P., displayed a metal "
    "object and said to her «give me the bag or I'll stab you», thereby getting her to hand over her handbag, in which she "
    "was carrying her mobile phone, valued at 620 euros, and a wallet with 85 euros.",
    "The defendant fled on an electric scooter, wearing a black jacket with a reflective stripe on the left sleeve.",
    "At 00:20 the phone was in the building where the defendant lives, and the following day it was found in his bedroom, "
    "switched off and without its SIM card, with his fingerprints on the case.",
    "The victim suffered no physical injuries, although she did suffer an anxiety attack. The phone has been recovered; "
    "the 85 euros have not.",
], strict=True):
    _par(_h.descripcion, _en)

for _h, (_desc, _motivo) in zip(_s.hechos_no_probados, [
    ("That the object displayed was a knife or another dangerous instrument.",
     "The victim did not see the blade clearly because it was dark, the camera does not show any object in his hands and "
     "no knife was found in the search."),
    ("That the defendant bought the phone from a stranger in a park.",
     "He provides nothing to corroborate it, he does not explain why he switched it off and removed the SIM, and his friend "
     "left at half past eleven, before the events, so he gives him no alibi."),
], strict=True):
    _par(_h.descripcion, _desc)
    _par(_h.motivo, _motivo)

for _f, _en in zip(_s.fundamentos_de_derecho, [
    "The proven facts constitute an offence of robbery with violence or intimidation against persons: the defendant, with "
    "intent to profit, took movable property belonging to another by overcoming the victim's will with a serious and "
    "immediate threat.",
    "Perpetration is established by circumstantial evidence that is plural, converging and not rebutted: the match in "
    "clothing and means of escape, the location of the phone in his building 35 minutes later, its discovery switched off "
    "and without a SIM in his bedroom and his fingerprints on the case. The identification at the parade, made with "
    "reservations, merely corroborates that evidence.",
    "The aggravated form for the use of weapons or other dangerous means does not apply: it is a fact that must be proven "
    "with the same certainty as the rest, and it has not been established.",
    "Nor does the penalty one degree lower for lesser seriousness of the intimidation apply: threatening to injure the "
    "victim, at night and coming up behind her, is not minor intimidation even though there was no physical contact.",
    "There are no circumstances modifying criminal liability, so the penalty is set within the whole legal range in the "
    "light of the seriousness of the act and the personal circumstances; a penalty close to the minimum is imposed given "
    "the absence of a criminal record and the recovery of the phone, with the accessory penalty of special "
    "disqualification from standing for public office.",
    "Everyone who is criminally liable for an offence is also civilly liable: the defendant must pay back to the victim "
    "the 85 euros that were not recovered.",
], strict=True):
    _par(_f.texto, _en)

_v = _s.valoracion_argumentos
for _lista, _ens in (
    (_v.fiscal_aceptados, [
        "The taking of the handbag by means of threats constitutes robbery with intimidation",
        "Perpetration follows from converging evidence: clothing, scooter, location, discovery of the phone without a SIM "
        "and fingerprints",
        "The account of the purchase from a stranger is not credible",
        "The victim should be compensated with 85 euros",
    ]),
    (_v.fiscal_rechazados, [
        "The aggravated form for the use of weapons: it has not been proven that the object was a knife",
        "The penalty of 4 years, which depended on that aggravated form",
    ]),
    (_v.defensa_aceptados, [
        "The use of a knife has not been established",
        "The identification at the parade would not, on its own, be enough to identify the perpetrator",
    ]),
    (_v.defensa_rechazados, [
        "The purchase of the phone from a stranger, which has no support at all",
        "The alibi: the friend left before the events",
        "In dubio pro reo: the evidence leaves no reasonable doubt about who the perpetrator was",
        "The lesser seriousness of the intimidation",
    ]),
):
    for _es, _en in zip(_lista, _ens, strict=True):
        _par(_es, _en)
