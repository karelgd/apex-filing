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
    38: ("Most recent U.S. entry: when does your authorized status expire? (MM/DD/YYYY)", "Entrada más reciente a Estados Unidos: ¿cuándo vence su estatus autorizado? (MM/DD/AAAA)"),
    45: ("What is your passport number?", "¿Cuál es su número de pasaporte?"),
    46: ("Which country issued your last passport or travel document?", "¿Qué país emitió su último pasaporte o documento de viaje?"),
    47: ("When does your passport or travel document expire? (MM/DD/YYYY)", "¿Cuándo vence su pasaporte o documento de viaje? (MM/DD/AAAA)"),
    48: ("What is your travel document number, if any?", "¿Cuál es su número de documento de viaje, si tiene uno?"),
    49: ("What is your native language, including dialect if applicable?", "¿Cuál es su idioma nativo, incluido el dialecto si corresponde?"),
    50: ("Are you fluent in English?", "¿Habla inglés con fluidez?"),
    51: ("What other languages do you speak fluently?", "¿Qué otros idiomas habla con fluidez?"),
    58: ("Are you unmarried?", "¿Actualmente no está casado/a?"),
    86: ("Do you have any children, regardless of age, location or marital status?", "¿Tiene hijos, independientemente de su edad, ubicación o estado civil?"),
    87: ("How many children do you have in total?", "¿Cuántos hijos tiene en total?"),
    313: ("Print your complete name for the applicant declaration.", "Escriba su nombre completo para la declaración del solicitante."),
    314: ("Write your name in your native alphabet.", "Escriba su nombre en su alfabeto nativo."),
    315: ("Did your spouse, parent or children assist you in completing this application?", "¿Su cónyuge, padre, madre o hijos le ayudaron a completar esta solicitud?"),
    316: ("First family member who helped: full name.", "Primer familiar que le ayudó: nombre completo."),
    317: ("First family member who helped: relationship to you.", "Primer familiar que le ayudó: parentesco con usted."),
    318: ("Second family member who helped: full name.", "Segundo familiar que le ayudó: nombre completo."),
    319: ("Second family member who helped: relationship to you.", "Segundo familiar que le ayudó: parentesco con usted."),
    320: ("Did someone other than your spouse, parent or children prepare this application?", "¿Alguien que no sea su cónyuge, padre, madre o hijos preparó esta solicitud?"),
    321: ("Have you received a list of people who may assist with your asylum claim at little or no cost?", "¿Le han proporcionado una lista de personas que podrían ayudarle con su solicitud de asilo a bajo costo o gratis?"),
    322: ("Date of the applicant's signature (MM/DD/YYYY). Leave blank until signing.", "Fecha de la firma del solicitante (MM/DD/AAAA). Déjela en blanco hasta firmar."),
    334: ("Supplement A: your A-Number, if any.", "Suplemento A: su número A, si tiene uno."),
    335: ("Supplement A: date (MM/DD/YYYY).", "Suplemento A: fecha (MM/DD/AAAA)."),
    336: ("Supplement A: applicant's full name.", "Suplemento A: nombre completo del solicitante."),
    381: ("Supplement B: your A-Number, if any.", "Suplemento B: su número A, si tiene uno."),
    382: ("Supplement B: date (MM/DD/YYYY).", "Suplemento B: fecha (MM/DD/AAAA)."),
    383: ("Supplement B: applicant's full name.", "Suplemento B: nombre completo del solicitante."),
    384: ("Supplement B: which part of the form does this information relate to?", "Suplemento B: ¿a qué parte del formulario corresponde esta información?"),
    385: ("Supplement B: which question number does this information relate to?", "Suplemento B: ¿a qué número de pregunta corresponde esta información?"),
    386: ("Supplement B: provide the additional information.", "Suplemento B: proporcione la información adicional."),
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
    310: "Si respondió sí, explique por qué no presentó la solicitud durante el primer año después de su llegada. Debe estar preparado/a para explicarlo en su entrevista o audiencia. Consulte las instrucciones del formulario, Parte 1, Sección V, Parte C, para orientación sobre cómo responder.",
    311: "¿Usted o algún familiar incluido en esta solicitud ha cometido un delito o ha sido arrestado, acusado, condenado o sentenciado por algún delito en Estados Unidos?",
    312: "Si respondió sí, describa cada incidente: qué ocurrió y sus circunstancias, fechas, duración de la sentencia, lugar, duración de la detención o encarcelamiento, motivos de la detención o condena, cargos formales contra usted o los familiares incluidos y motivos de liberación. Adjunte documentos sobre los incidentes, si están disponibles, o explique por qué no lo están.",
}

ADDRESS = [("street number and name", "número y nombre de la calle"), ("apartment or unit", "apartamento o unidad"),
           ("city", "ciudad"), ("state", "estado"), ("ZIP code", "código postal"),
           ("telephone area code (first 3 digits)", "código de área del teléfono (primeros 3 dígitos)"),
           ("telephone number (remaining 7 digits)", "número de teléfono (los otros 7 dígitos)")]
for number, field in zip(range(9, 16), ADDRESS):
    DIRECT[number] = (f"Your current U.S. residence: {field[0]}.", f"Su residencia actual en Estados Unidos: {field[1]}.")
for number, field in zip(range(16, 24), [
        ("in-care-of name, if applicable", "nombre de la persona a cuyo cuidado recibe correo, si corresponde"),
        ADDRESS[5], ADDRESS[6], *ADDRESS[:5]]):
    DIRECT[number] = (f"Mailing address, if different: {field[0]}.", f"Dirección postal, si es diferente: {field[1]}.")
for entry, indices in [(1, (35, 36, 37)), (2, (39, 40, 41)), (3, (42, 43, 44))]:
    for number, field in zip(indices, [("entry date (MM/DD/YYYY)", "fecha de entrada (MM/DD/AAAA)"),
                                       ("place of entry", "lugar de entrada"), ("status at entry", "estatus al entrar")]):
        DIRECT[number] = (f"U.S. entry {entry} (most recent first): {field[0]}.", f"Entrada {entry} a Estados Unidos (la más reciente primero): {field[1]}.")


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
        return spec["prompt"], NARRATIVE_ES[number]
    if 59 <= number <= 85 or 88 <= number <= 183 or 337 <= number <= 380:
        if number < 88:
            role = ("Your spouse", "Su cónyuge")
        elif number <= 183:
            child = (number - 88) // 24 + 1
            role = (f"Child {child}", f"Hijo/a {child}")
        else:
            child = 5 if number <= 358 else 6
            role = (f"Additional child {child}", f"Hijo/a adicional {child}")
        field = person_field(spec["prompt"])
        return (f"{role[0]}: {field[0]}", f"{role[1]}: {field[1]}")
    if 184 <= number <= 225:
        first, count = (184, 2) if number < 196 else (196, 5)
        row, column = divmod(number - first, 6)
        fields = [("street number and name", "número y nombre de la calle"), ("city or town", "ciudad o pueblo"),
                  ("department, province or state", "departamento, provincia o estado"), ("country", "país"),
                  ("from date (MM/YY)", "fecha de inicio (MM/AA)"), ("to date (MM/YY)", "fecha de finalización (MM/AA)")]
        role = (("Last address before entering the U.S." if row == 0 else "Last address in the country where you fear persecution"),
                ("Última dirección antes de entrar a Estados Unidos" if row == 0 else "Última dirección en el país donde teme persecución")) if count == 2 else (
                f"Residence {row+1} during the past 5 years (current first)", f"Residencia {row+1} de los últimos 5 años (la actual primero)")
        return tuple(f"{role[i]}: {fields[column][i]}." for i in (0, 1))
    if 226 <= number <= 257:
        school = number < 246
        row, column = divmod(number-(226 if school else 246), 5 if school else 4)
        fields = [("school name", "nombre de la escuela"), ("type of school", "tipo de escuela"), ("school address", "dirección de la escuela"),
                  ("attended from (MM/YY)", "asistió desde (MM/AA)"), ("attended until (MM/YY)", "asistió hasta (MM/AA)")] if school else [
                  ("employer name and address", "nombre y dirección del empleador"), ("occupation", "ocupación"),
                  ("from date (MM/YY)", "fecha de inicio (MM/AA)"), ("to date (MM/YY)", "fecha de finalización (MM/AA)")]
        roles = (f"School {row+1} (most recent first)", f"Escuela {row+1} (la más reciente primero)") if school else (
                f"Employment {row+1} in the past 5 years (current first)", f"Empleo {row+1} en los últimos 5 años (el actual primero)")
        return tuple(f"{roles[i]}: {fields[column][i]}." for i in (0, 1))
    if 258 <= number <= 281:
        row = (number-258)//4
        role = [("Your mother", "Su madre"), ("Your father", "Su padre")][row] if row < 2 else (f"Sibling {row-1}", f"Hermano/a {row-1}")
        prompt = spec["prompt"]
        field = ("full name", "nombre completo") if "Full Name" in prompt else ("city/town and country of birth", "ciudad o pueblo y país de nacimiento") if "Birth" in prompt else ("is this person deceased?", "¿ha fallecido esta persona?") if "Check Deceased" in prompt else ("current location", "ubicación actual")
        return tuple(f"{role[i]}: {field[i]}" for i in (0, 1))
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
