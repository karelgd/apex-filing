"""Reviewed bilingual presentation; PDF names, keys and option values stay stable."""
RESERVED = set(range(52, 58))
PAIRS = {82: 83, 84: 85, 106: 107, 110: 111, 130: 131, 134: 135,
         156: 157, 158: 159, 180: 181, 182: 183}
SECTIONS = {
    1: ("About you", "Sobre usted"), 2: ("Your spouse and children", "Su cónyuge e hijos"),
    3: ("Your children (continued)", "Sus hijos (continuación)"),
    4: ("Your background", "Sus antecedentes"), 5: ("Your application", "Su solicitud"),
    6: ("Your application (continued)", "Su solicitud (continuación)"),
    7: ("Additional information", "Información adicional"),
    8: ("Additional information (continued)", "Información adicional (continuación)"),
    9: ("Applicant details", "Datos del solicitante"),
    11: ("Additional children", "Hijos adicionales"),
    12: ("Additional information supplement", "Suplemento de información adicional"),
}

# Tuples contain English first, then Spanish. Repeated rows share the same wording.
DIRECT = {
    1: ("Do you also want to apply for withholding of removal under the Convention Against Torture?", "¿También desea solicitar la suspensión de remoción bajo la Convención Contra la Tortura?"),
    2: ("What is your Alien Registration Number (A-Number), if any?", "¿Cuál es su número de extranjero (número A), si tiene uno?"),
    3: ("What is your U.S. Social Security number, if any?", "¿Cuál es su número de Seguro Social de Estados Unidos, si tiene uno?"),
    4: ("What is your USCIS online account number, if any?", "¿Cuál es su número de cuenta en línea de USCIS, si tiene uno?"),
    5: ("What are your complete last names?", "¿Cuáles son sus apellidos completos?"),
    6: ("What is your first name?", "¿Cuál es su primer nombre?"),
    7: ("What is your middle name, if any?", "¿Cuál es su segundo nombre, si tiene uno?"),
    8: ("What other names have you used, including maiden names and aliases?", "¿Qué otros nombres ha usado, incluidos apellidos de soltera y alias?"),
    24: ("What is your sex?", "¿Cuál es su sexo?"),
    25: ("What is your marital status?", "¿Cuál es su estado civil?"),
    26: ("What is your date of birth? (MM/DD/YYYY)", "¿Cuál es su fecha de nacimiento? (MM/DD/AAAA)"),
    27: ("In which city and country were you born?", "¿En qué ciudad y país nació?"),
    28: ("What is your current nationality (citizenship)?", "¿Cuál es su nacionalidad (ciudadanía) actual?"),
    29: ("What was your nationality at birth?", "¿Cuál era su nacionalidad al nacer?"),
    30: ("What is your race, ethnic group or tribal group?", "¿Cuál es su raza, grupo étnico o grupo tribal?"),
    31: ("What is your religion?", "¿Cuál es su religión?"),
    32: ("Which statement describes your Immigration Court proceedings?", "¿Qué declaración describe sus procedimientos ante la Corte de Inmigración?"),
    33: ("When did you last leave your country? (MM/DD/YYYY)", "¿Cuándo salió por última vez de su país? (MM/DD/AAAA)"),
    34: ("What is your current I-94 number, if any?", "¿Cuál es su número I-94 actual, si tiene uno?"),
    38: ("When does your authorized stay expire? (MM/DD/YYYY)", "¿Cuándo vence su estadía autorizada? (MM/DD/AAAA)"),
    45: ("What is your passport number?", "¿Cuál es su número de pasaporte?"),
    46: ("Which country issued your last passport or travel document?", "¿Qué país emitió su último pasaporte o documento de viaje?"),
    47: ("When does your passport or travel document expire? (MM/DD/YYYY)", "¿Cuándo vence su pasaporte o documento de viaje? (MM/DD/AAAA)"),
    48: ("What is your travel document number, if any?", "¿Cuál es su número de documento de viaje, si tiene uno?"),
    49: ("What is your native language, including dialect if applicable?", "¿Cuál es su idioma nativo, incluido el dialecto si corresponde?"),
    50: ("Are you fluent in English?", "¿Habla inglés con fluidez?"),
    51: ("What other languages do you speak fluently?", "¿Qué otros idiomas habla con fluidez?"),
    58: ("Are you unmarried?", "¿Actualmente no está casado/a?"),
    66: ("What other names has your spouse used, including maiden names and aliases?", "¿Qué otros nombres ha usado su cónyuge, incluidos apellidos de soltera y alias?"),
    86: ("Do you have any children, regardless of age, location or marital status?", "¿Tiene hijos, independientemente de su edad, ubicación o estado civil?"),
    87: ("How many children do you have in total?", "¿Cuántos hijos tiene en total?"),
    313: ("What is your full name?", "¿Cuál es su nombre completo?"),
    314: ("How do you write your name in your native alphabet?", "¿Cómo se escribe su nombre en su alfabeto nativo?"),
    315: ("Did your spouse, parent or children assist you in completing this application?", "¿Su cónyuge, padre, madre o hijos le ayudaron a completar esta solicitud?"),
    316: ("What is the full name of the first relative who helped you?", "¿Cuál es el nombre completo del primer familiar que le ayudó?"),
    317: ("How is the first person who helped you related to you?", "¿Qué parentesco tiene con usted el primer familiar que le ayudó?"),
    318: ("What is the full name of the second relative who helped you?", "¿Cuál es el nombre completo del segundo familiar que le ayudó?"),
    319: ("How is the second person who helped you related to you?", "¿Qué parentesco tiene con usted el segundo familiar que le ayudó?"),
    320: ("Did someone other than your spouse, parent or children prepare this application?", "¿Alguien que no sea su cónyuge, padre, madre o hijos preparó esta solicitud?"),
    321: ("Have you received a list of people who may assist with your asylum claim at little or no cost?", "¿Le han proporcionado una lista de personas que podrían ayudarle con su solicitud de asilo a bajo costo o gratis?"),
    322: ("Date of the applicant's signature (MM/DD/YYYY). Leave blank until signing.", "Fecha de la firma del solicitante (MM/DD/AAAA). Déjela en blanco hasta firmar."),
    334: ("What is your A-Number, if any?", "¿Cuál es su número A, si tiene uno?"),
    335: ("What is today's date? (MM/DD/YYYY)", "¿Cuál es la fecha de hoy? (MM/DD/AAAA)"),
    336: ("What is your full name?", "¿Cuál es su nombre completo?"),
    381: ("What is your A-Number, if any?", "¿Cuál es su número A, si tiene uno?"),
    382: ("What is today's date? (MM/DD/YYYY)", "¿Cuál es la fecha de hoy? (MM/DD/AAAA)"),
    383: ("What is your full name?", "¿Cuál es su nombre completo?"),
    384: ("Which part of the form is your additional information about?", "¿A qué parte del formulario corresponde la información que desea agregar?"),
    385: ("Which question number is your additional information about?", "¿A qué número de pregunta corresponde la información que desea agregar?"),
    386: ("What additional information would you like to provide?", "¿Qué información adicional desea agregar?"),
}

NARRATIVE_ES = {
    288: "¿Usted, su familia, amigos cercanos o colegas han sufrido daños, maltrato o amenazas de alguien en el pasado?",
    289: "Si respondió sí, explique detalladamente: 1) qué sucedió; 2) cuándo ocurrieron los daños, el maltrato o las amenazas; 3) quién los causó; y 4) por qué cree que ocurrieron.",
    290: "¿Teme sufrir daños o maltrato si regresa a su país de origen?",
    291: "Si respondió sí, explique detalladamente: 1) qué daños o maltrato teme; 2) quién cree que le causaría esos daños o maltrato; y 3) por qué cree que podría sufrirlos.",
    292: "¿Usted o sus familiares han sido acusados formalmente o de otro modo, arrestados, detenidos, interrogados, condenados, sentenciados o encarcelados en algún país distinto de Estados Unidos, incluso por una infracción migratoria?",
    293: "Si respondió sí, explique las circunstancias y los motivos de cada una de esas acciones.",
    294: "¿Usted o sus familiares han pertenecido o estado vinculados a organizaciones o grupos de su país de origen, como partidos políticos, grupos estudiantiles, sindicatos, organizaciones religiosas, grupos militares o paramilitares, patrullas civiles, guerrillas, grupos étnicos, organizaciones de derechos humanos, prensa o medios de comunicación?",
    295: "Si respondió sí, describa para cada persona su nivel de participación, los cargos de liderazgo u otros puestos y el tiempo de participación en cada organización o actividad.",
    296: "¿Usted o sus familiares siguen participando de alguna manera en esas organizaciones o grupos?",
    297: "Si respondió sí, describa para cada persona su nivel actual de participación, los cargos de liderazgo u otros puestos actuales y el tiempo de participación en cada organización o grupo.",
    298: "¿Teme ser sometido/a a tortura en su país de origen o en otro país al que podrían devolverle?",
    299: "Si respondió sí, explique por qué tiene miedo y describa la tortura que teme, quién la infligiría y por qué.",
    300: "¿Usted, su cónyuge, hijos, padres o hermanos han solicitado al Gobierno de Estados Unidos el estatus de refugiado, asilo o suspensión de remoción?",
    301: "Si respondió sí, explique la decisión y qué sucedió con el estatus recibido por usted o esos familiares. Indique si estuvo incluido/a en la solicitud de su padre, madre o cónyuge y, de ser así, incluya su número A. Si un juez de inmigración o la Junta de Apelaciones de Inmigración le negó el asilo, describa los cambios en las condiciones de su país o en sus circunstancias personales desde la denegación que puedan afectar su elegibilidad para asilo.",
    302: "Después de salir del país del que solicita asilo, ¿usted, su cónyuge o sus hijos que ahora están en Estados Unidos viajaron por otro país o residieron en él antes de entrar a Estados Unidos?",
    303: "¿Usted, su cónyuge, hijos u otros familiares, como padres o hermanos, han solicitado o recibido algún estatus legal en un país distinto de aquel del que ahora solicita asilo?",
    304: "Si respondió sí a cualquiera de las dos preguntas anteriores, indique para cada persona: cada país, el tiempo de estadía, el estatus que tenía, los motivos de salida, si tiene derecho a regresar para residir legalmente y si solicitó estatus de refugiado o asilo allí; si no lo solicitó, explique por qué.",
    305: "¿Usted, su cónyuge o sus hijos han ordenado, incitado, ayudado o participado de otra forma en causar daño o sufrimiento a alguien por su raza, religión, nacionalidad, pertenencia a un grupo social particular u opinión política?",
    306: "Si respondió sí, describa detalladamente cada incidente y la participación de usted, su cónyuge o sus hijos.",
    307: "Después de salir del país donde sufrió o teme sufrir daños, ¿regresó a ese país?",
    308: "Si respondió sí, describa detalladamente las circunstancias de cada visita: fechas, motivos y tiempo que permaneció en ese país.",
    309: "¿Está presentando esta solicitud más de un año después de su última llegada a Estados Unidos?",
    310: "Si respondió sí, ¿por qué no presentó la solicitud durante el primer año después de llegar? Deberá explicar los motivos en su entrevista o audiencia.",
    311: "¿Usted o algún familiar incluido en esta solicitud ha cometido un delito o ha sido arrestado, acusado, condenado o sentenciado por algún delito en Estados Unidos?",
    312: "Si respondió sí, describa cada incidente: qué ocurrió y sus circunstancias, fechas, duración de la sentencia, lugar, duración de la detención o encarcelamiento, motivos de la detención o condena, cargos formales contra usted o los familiares incluidos y motivos de liberación. Adjunte documentos sobre los incidentes, si están disponibles, o explique por qué no lo están.",
}

NARRATIVE_EN = {
    288: "Have you, your family, close friends or colleagues ever been harmed, mistreated or threatened?",
    289: "If yes, explain what happened, when it happened, who caused it, and why you believe it happened.",
    290: "Do you fear harm or mistreatment if you return to your home country?",
    291: "If yes, describe the harm you fear, who you believe would cause it, and why you believe it could happen.",
    292: "Have you or your relatives ever been accused, charged, arrested, detained, questioned, convicted, sentenced or imprisoned outside the U.S., including for an immigration violation?",
    293: "If yes, explain what happened and the reasons for each action.",
    294: "Have you or your relatives ever belonged to or been associated with groups in your home country? Include political parties, student groups, unions, religious groups, military or paramilitary groups, civil patrols, guerrilla groups, ethnic groups, human rights groups, or the press or media, among others.",
    295: "If yes, describe each person's participation, leadership or other positions, and how long they were involved in each group or activity.",
    296: "Do you or your relatives still participate in any of those groups?",
    297: "If yes, describe each person's current participation, leadership or other positions, and how long they have been involved in each group.",
    298: "Are you afraid of being tortured in your home country or another country you could be returned to?",
    299: "If yes, explain why you are afraid, the torture you fear, who would cause it, and why.",
    300: "Have you, your spouse, children, parents or siblings ever applied to the U.S. government for refugee status, asylum or withholding of removal?",
    301: "If yes, explain the decision and what happened to any status received. Were you included in a parent's or spouse's application? If so, give their A-Number. If an immigration judge or the Board of Immigration Appeals denied your asylum, describe any changes in your country or personal circumstances since the denial that may affect your eligibility.",
    302: "After leaving the country you are seeking asylum from, did you, your spouse or your children now in the U.S. travel through or live in another country before entering the U.S.?",
    303: "Have you, your spouse, children or other relatives, such as parents or siblings, ever applied for or received lawful status in another country, other than the one you are seeking asylum from?",
    304: "If you answered yes about other countries, give each person's countries, length of stay, status, reasons for leaving, and whether they can return to live there lawfully. Did they apply for refugee status or asylum there? If not, explain why.",
    305: "Have you, your spouse or your children ever ordered, encouraged, helped or otherwise participated in harming someone because of their race, religion, nationality, membership in a particular social group or political beliefs?",
    306: "If yes, describe each incident and how you, your spouse or your children were involved.",
    307: "After leaving the country where you were harmed or fear harm, did you return there?",
    308: "If yes, describe each visit, including its dates, purpose, circumstances and how long you stayed.",
    309: "Are you applying more than one year after your last arrival in the U.S.?",
    310: "If yes, why did you not apply during your first year after arriving? Be prepared to explain the reasons at your interview or hearing.",
    311: "Have you or any relative included in this application ever committed a crime or been arrested, charged, convicted or sentenced for a crime in the U.S.?",
    312: "If yes, describe each incident: what happened and its circumstances, dates, location, sentence length, time detained or imprisoned, reasons for detention or conviction, formal charges, and reasons for release. Provide related documents if available, or explain why they are unavailable.",
}

ADDRESS = [("What is your street address?", "¿Cuál es su dirección?"),
           ("What is your apartment or unit number, if any?", "¿Cuál es su número de apartamento o unidad, si tiene uno?"),
           ("What city do you live in?", "¿En qué ciudad vive?"), ("What state do you live in?", "¿En qué estado vive?"),
           ("What is your ZIP code?", "¿Cuál es su código postal?")]
for number, text in zip(range(9, 14), ADDRESS):
    DIRECT[number] = text
for number, text in zip(range(19, 24), ADDRESS):
    DIRECT[number] = text
DIRECT.update({
    14: ("What is your phone number?", "¿Cuál es su número de teléfono?"),
    15: ("What are the last 7 digits of your phone number?", "¿Cuáles son los últimos 7 dígitos de su teléfono?"),
    16: ("Whose name should appear on your mail, if not yours?", "¿A nombre de quién recibe su correo, si no es el suyo?"),
    17: ("What phone number can we use for your mailing address, if different?", "¿Qué teléfono podemos usar para su dirección postal, si es diferente?"),
    18: ("What are the last 7 digits of that phone number?", "¿Cuáles son los últimos 7 dígitos de ese teléfono?"),
})
for entry, indices in [(1, (35, 36, 37)), (2, (39, 40, 41)), (3, (42, 43, 44))]:
    visit_en = ["most recent", "second-most-recent", "third-most-recent"][entry - 1]
    visit_es = ["última", "penúltima", "antepenúltima"][entry - 1]
    for number, text in zip(indices, [
        (f"When was your {visit_en} entry to the U.S.? (MM/DD/YYYY)", f"¿Cuándo fue su {visit_es} entrada a Estados Unidos? (MM/DD/AAAA)"),
        (f"Where did you enter the U.S. on your {visit_en} visit?", f"¿Por dónde entró a Estados Unidos en su {visit_es} visita?"),
        (f"What immigration status did you have at your {visit_en} U.S. entry?", f"¿Con qué estatus migratorio hizo su {visit_es} entrada a Estados Unidos?"),
    ]):
        DIRECT[number] = text


def address_title(start):
    if start == 184:
        return "Where did you, the applicant, last live before entering the U.S.?", "¿Dónde vivía usted antes de entrar a Estados Unidos?"
    if start == 190:
        return "What was your last address in the country where you fear persecution?", "¿Cuál fue su última dirección en el país donde teme persecución?"
    row = (start - 196) // 6 + 1
    if row == 1:
        return "Where do you live now, and since when?", "¿Dónde vive actualmente y desde cuándo?"
    return (f"What was your previous address ({row - 1}), within the past 5 years?",
            f"¿Cuál fue su dirección anterior ({row - 1}), en los últimos 5 años?")


def person_field(prompt):
    lower = prompt.lower()
    for text, result in [
        ("alien registration", ("A-Number, if any", "número A, si tiene uno")),
        ("passport/identification", ("passport or ID card number, if any", "número de pasaporte o documento de identidad, si tiene uno")),
        ("social security", ("U.S. Social Security number, if any", "número de Seguro Social de Estados Unidos, si tiene uno")),
        ("complete last name", ("complete last names", "apellidos completos")),
        ("first name", ("first name", "primer nombre")), ("middle name", ("middle name", "segundo nombre")),
        ("maiden name", ("maiden name", "apellido de soltera")),
        ("date of marriage", ("date of marriage (MM/DD/YYYY)", "fecha del matrimonio (MM/DD/AAAA)")),
        ("place of marriage", ("place of marriage", "lugar del matrimonio")),
        ("date of birth", ("date of birth (MM/DD/YYYY)", "fecha de nacimiento (MM/DD/AAAA)")),
        ("city and country of birth", ("city and country of birth", "ciudad y país de nacimiento")),
        ("marital status", ("marital status", "estado civil")),
        ("nationality", ("nationality (citizenship)", "nacionalidad (ciudadanía)")),
        ("race", ("race, ethnic group or tribal group", "raza, grupo étnico o grupo tribal")),
        ("sex", ("sex", "sexo")),
        ("court proceedings", ("in Immigration Court proceedings?", "¿está en procedimientos ante la Corte de Inmigración?")),
        ("to be included", ("if in the U.S., should this person be included in this application?", "si está en Estados Unidos, ¿se incluirá a esta persona en esta solicitud?")),
        ("enter location", ("current location if outside the U.S.", "ubicación actual si está fuera de Estados Unidos")),
        ("is this person in", ("currently in the U.S.?", "¿se encuentra actualmente en Estados Unidos?")),
        ("is this child in", ("currently in the U.S.?", "¿se encuentra actualmente en Estados Unidos?")),
        ("place of last entry", ("place of most recent U.S. entry", "lugar de su entrada más reciente a Estados Unidos")),
        ("date of last entry", ("date of most recent U.S. entry (MM/DD/YYYY)", "fecha de su entrada más reciente a Estados Unidos (MM/DD/AAAA)")),
        ("i-94", ("I-94 number, if any", "número I-94, si tiene uno")),
        ("when last admitted", ("status at last admission (visa type, if any)", "estatus en su última admisión (tipo de visa, si tiene una)")),
        ("current status", ("current immigration status", "estatus migratorio actual")),
        ("expiration date", ("expiration of authorized stay, if any (MM/DD/YYYY)", "vencimiento de la estadía autorizada, si corresponde (MM/DD/AAAA)")),
        ("previous arrival", ("date of previous U.S. arrival, if applicable (MM/DD/YYYY)", "fecha de una llegada anterior a Estados Unidos, si corresponde (MM/DD/AAAA)")),
    ]:
        if text in lower:
            return result
    raise ValueError(f"Untranslated person question: {prompt}")


def person_question(prompt, person):
    field_en, field_es = person_field(prompt)
    en, es = person
    special = {
        "date of marriage (MM/DD/YYYY)": ("When did you get married? (MM/DD/YYYY)", "¿Cuándo se casó? (MM/DD/AAAA)"),
        "place of marriage": ("Where did you get married?", "¿Dónde se casó?"),
        "in Immigration Court proceedings?": (f"Is {en} in Immigration Court proceedings?", f"¿Está {es} en procedimientos ante la Corte de Inmigración?"),
        "if in the U.S., should this person be included in this application?": (f"If {en} is in the U.S., do you want to include them in this application?", f"Si {es} está en Estados Unidos, ¿desea incluirlo/a en esta solicitud?"),
        "current location if outside the U.S.": (f"If {en} is outside the U.S., where are they now?", f"Si {es} está fuera de Estados Unidos, ¿dónde se encuentra?"),
        "currently in the U.S.?": (f"Is {en} currently in the U.S.?", f"¿Se encuentra {es} en Estados Unidos?"),
        "date of birth (MM/DD/YYYY)": (f"When was {en} born? (MM/DD/YYYY)", f"¿Cuándo nació {es}? (MM/DD/AAAA)"),
        "city and country of birth": (f"In what city and country was {en} born?", f"¿En qué ciudad y país nació {es}?"),
        "place of most recent U.S. entry": (f"Where did {en} last enter the U.S.?", f"¿Por dónde entró {es} a Estados Unidos por última vez?"),
        "date of most recent U.S. entry (MM/DD/YYYY)": (f"When did {en} last enter the U.S.? (MM/DD/YYYY)", f"¿Cuándo entró {es} a Estados Unidos por última vez? (MM/DD/AAAA)"),
        "status at last admission (visa type, if any)": (f"What immigration status did {en} have when last admitted to the U.S.? Include the visa type, if any.", f"¿Con qué estatus migratorio fue admitido/a {es} a Estados Unidos por última vez? Incluya el tipo de visa, si tenía una."),
        "expiration of authorized stay, if any (MM/DD/YYYY)": (f"When does {en}'s authorized stay expire, if applicable? (MM/DD/YYYY)", f"¿Cuándo vence la estadía autorizada de {es}, si corresponde? (MM/DD/AAAA)"),
        "date of previous U.S. arrival, if applicable (MM/DD/YYYY)": (f"If {en} previously visited the U.S., when did they arrive? (MM/DD/YYYY)", f"Si {es} visitó Estados Unidos anteriormente, ¿cuándo llegó? (MM/DD/AAAA)"),
    }
    if field_en in special:
        return special[field_en]
    article = "los" if field_en == "complete last names" else "la" if field_en in {
        "nationality (citizenship)", "race, ethnic group or tribal group"} else "el"
    plural = field_en == "complete last names"
    return (f"What {'are' if plural else 'is'} {en}'s {field_en}?",
            f"¿{'Cuáles son' if plural else 'Cuál es'} {article} {field_es.split(', si tiene uno')[0]} de {es}" +
            (", si tiene uno" if ", si tiene uno" in field_es else "") + "?")


def question_text(spec):
    number = int(spec["key"].split("_")[1])
    if number in DIRECT:
        return DIRECT[number]
    if 282 <= number <= 287:
        reasons = [("race", "raza"), ("political opinion", "opinión política"), ("religion", "religión"),
                   ("membership in a particular social group", "pertenencia a un grupo social particular"),
                   ("nationality", "nacionalidad"), ("the Convention Against Torture", "la Convención Contra la Tortura")]
        reason = reasons[number-282]
        return f"Is {reason[0]} a basis for your asylum or withholding-of-removal application?", f"¿Su solicitud de asilo o suspensión de remoción se basa en {reason[1]}?"
    if number in NARRATIVE_ES:
        return NARRATIVE_EN[number], NARRATIVE_ES[number]
    if 59 <= number <= 85 or 88 <= number <= 183 or 337 <= number <= 380:
        if number < 88:
            role = ("your spouse", "su cónyuge")
        elif number <= 183:
            child = (number - 88) // 24 + 1
            role = (f"your child ({child})", f"su hijo/a ({child})")
        else:
            child = 5 if number <= 358 else 6
            role = (f"your child ({child})", f"su hijo/a ({child})")
        return person_question(spec["prompt"], role)
    if 184 <= number <= 225:
        first, count = (184, 2) if number < 196 else (196, 5)
        row, column = divmod(number - first, 6)
        fields = [("street number and name", "número y nombre de la calle"), ("city or town", "ciudad o pueblo"),
                  ("department, province or state", "departamento, provincia o estado"), ("country", "país"),
                  ("from date (MM/YY)", "fecha de inicio (MM/AA)"), ("to date (MM/YY)", "fecha de finalización (MM/AA)")]
        role = address_title(first + row * 6)
        return tuple(f"{role[i]}: {fields[column][i]}." for i in (0, 1))
    if 226 <= number <= 257:
        school = number < 246
        row, column = divmod(number-(226 if school else 246), 5 if school else 4)
        number = row + 1
        fields = [
            (f"What is the name of school {number}? Start with the most recent.", f"¿Cómo se llama la escuela {number}? Comience por la más reciente."),
            (f"What type of school is school {number}?", f"¿Qué tipo de escuela es la escuela {number}?"),
            (f"What is the address of school {number}?", f"¿Cuál es la dirección de la escuela {number}?"),
            (f"When did you start attending school {number}? (MM/YY)", f"¿Cuándo comenzó a estudiar en la escuela {number}? (MM/AA)"),
            (f"When did you stop attending school {number}? (MM/YY)", f"¿Cuándo dejó de estudiar en la escuela {number}? (MM/AA)"),
        ] if school else [
            (f"Who was your employer for job {number} in the past 5 years, and what was their address? Start with your current or most recent job.", f"¿Cuál era el nombre y la dirección de su empleador en el trabajo {number} de los últimos 5 años? Comience por el actual o más reciente."),
            (f"What did you do at job {number}?", f"¿A qué se dedicaba en el trabajo {number}?"),
            (f"When did you start job {number}? (MM/YY)", f"¿Cuándo comenzó el trabajo {number}? (MM/AA)"),
            (f"When did you leave job {number}? (MM/YY)", f"¿Cuándo terminó el trabajo {number}? (MM/AA)"),
        ]
        return fields[column]
    if 258 <= number <= 281:
        row = (number-258)//4
        en, es = [("your mother", "su madre"), ("your father", "su padre")][row] if row < 2 else (f"your sibling ({row-1})", f"su hermano/a ({row-1})")
        prompt = spec["prompt"]
        if "Full Name" in prompt:
            return f"What is {en}'s full name?", f"¿Cuál es el nombre completo de {es}?"
        if "Birth" in prompt:
            return f"In what city or town and country was {en} born?", f"¿En qué ciudad o pueblo y país nació {es}?"
        if "Check Deceased" in prompt:
            return f"Has {en} passed away?", f"¿Ha fallecido {es}?"
        return f"Where does {en} live now?", f"¿Dónde vive {es} actualmente?"
    if not spec["client"] or number in RESERVED:
        return spec["prompt"], "Campo reservado para la agencia o el Gobierno."
    raise ValueError(f"Missing bilingual text: {spec['key']}")


def choice_text(label):
    if label.startswith("A. I have never"):
        return "Nunca he estado en procedimientos ante la Corte de Inmigración."
    if label.startswith("B. I am now"):
        return "Actualmente estoy en procedimientos ante la Corte de Inmigración."
    if label.startswith("C. I am not"):
        return "Ya no estoy en procedimientos ante la Corte de Inmigración, pero lo estuve antes."
    if label.startswith("I do not have any children"):
        return "No tengo hijos."
    if label == "I have children":
        return "Tengo hijos."
    if label.startswith("Yes"):
        return "Sí"
    if label.startswith("No"):
        return "No"
    for english, spanish in {"Male": "Masculino", "Female": "Femenino", "Single": "Soltero/a", "Married": "Casado/a", "Divorced": "Divorciado/a", "Widowed": "Viudo/a"}.items():
        if label == english or label.endswith("Check " + english):
            return spanish
    raise ValueError(f"Untranslated choice: {label}")
