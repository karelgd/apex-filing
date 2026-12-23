"""Presentation-only branching and repeaters; official PDF keys never change."""
from copy import deepcopy

from managed_i589_content import SECTIONS, person_question

DATA_KEY = "i589_workflow"
MAX_ROWS = 100


def key(number):
    return f"i589_{number:03}"


def yes(value):
    return value.startswith("Yes") or value == "I have children"


def no(value):
    return value.startswith("No") or value.startswith("I do not have any children")


HELPERS = [
    ("mailing", 16, 1, "select", "Do you receive mail at a different address?", "¿Recibe su correo en una dirección diferente?", 0),
    ("entries", 35, 1, "number", "How many times have you entered the U.S. in total?", "¿Cuántas veces ha entrado a Estados Unidos en total?", 1),
    ("persecution_country", 190, 4, "select", "Is this the country where you suffered persecution?", "¿Es en este país donde usted sufrió persecución?", 0),
    ("residences", 196, 4, "number", "How many addresses have you lived at in the past 5 years? Include your current address.", "¿En cuántas direcciones ha vivido durante los últimos 5 años? Incluyendo la actual.", 1),
    ("schools", 226, 4, "number", "How many schools have you attended?", "¿A cuántas escuelas ha asistido?", 0),
    ("jobs", 246, 4, "number", "How many jobs have you had in the past 5 years? Include your current job.", "¿Cuántos trabajos ha tenido durante los últimos 5 años? Incluya el actual.", 0),
    ("siblings", 266, 4, "number", "How many siblings do you have? Include those who have passed away.", "¿Cuántos hermanos tiene? Incluya a los que han fallecido.", 0),
    ("helpers", 316, 9, "number", "How many relatives helped you complete this application?", "¿Cuántos familiares le ayudaron a completar esta solicitud?", 1),
    ("additional", 381, 12, "select", "Would you like to add any other information?", "¿Desea agregar alguna otra información?", 0),
]

# Name, first PDF question, row size, PDF row capacity, helper/count key.
REPEATERS = [
    ("entry", 35, 3, 3, "entries"), ("residence", 196, 6, 5, "residences"),
    ("school", 226, 5, 4, "schools"), ("job", 246, 4, 3, "jobs"),
    ("sibling", 266, 4, 4, "siblings"), ("helper", 316, 2, 2, "helpers"),
]

# Full name, birthplace, deceased flag, location. The third PDF row is reordered.
SIBLING_FIELDS = [(266, 267, 268, 269), (270, 271, 272, 273),
                  (274, 275, 277, 276), (278, 279, 280, 281)]
FAMILY_LOCATION_CONTROLS = {261: 260, 265: 264, **{row[3]: row[2] for row in SIBLING_FIELDS}}

# Follow-up -> controlling questions (all required), shared by PDF filtering and UI.
NARRATIVE_CONTROLS = {289: (288,), 291: (290,), 293: (292,), 295: (294,),
                      296: (294,), 297: (294, 296), 299: (298,), 301: (300,),
                      306: (305,), 308: (307,), 310: (309,), 312: (311,)}
NARRATIVE_GROUPS = [(288, 289), (290, 291), (292, 293), (294, 295, 296, 297),
                    (298, 299), (300, 301), (302, 303, 304), (305, 306),
                    (307, 308), (309, 310), (311, 312)]


class Branches:
    def __init__(self, questions, data):
        self.questions = {q["key"]: q for q in questions}
        self.data = data

    def answer(self, number):
        return self.questions.get(key(number), {}).get("value", "").strip()

    def count(self, name):
        if name == "children":
            if no(self.answer(86)):
                return 0
            raw = self.answer(87)
        else:
            raw = self.data.get(name, "")
        if str(raw).isascii() and str(raw).isdigit() and len(str(raw)) <= 3:
            return min(int(raw), MAX_ROWS)
        if name != "children" and name in self.data:
            return 0
        # Older cases predate helper questions. Infer used rows without modifying them.
        if name == "children":
            blocks = [(88, 111), (112, 135), (136, 159), (160, 183), (337, 358), (359, 380)]
        else:
            rule = next(r for r in REPEATERS if r[4] == name)
            _, start, size, capacity, _ = rule
            blocks = [(start + i * size, start + (i + 1) * size - 1) for i in range(capacity)]
            if name == "entries":
                blocks = [(35, 38), (39, 41), (42, 44)]
        return max((index for index, (start, end) in enumerate(blocks, 1)
                    if any(self.answer(n) for n in range(start, end + 1))), default=0)

    def married(self):
        value = self.answer(25)
        return value == "Married" if value else any(self.answer(n) for n in range(59, 86))

    def children(self):
        value = self.answer(86)
        return yes(value) if value else self.count("children") > 0

    def in_us(self, number):
        value = self.answer(number)
        # Keep legacy information reviewable until a controlling answer is supplied.
        return yes(value) if value else any(self.answer(n) for n in range(number + 2, number + 10))

    def child_number(self, number):
        if 88 <= number <= 183:
            return (number - 88) // 24 + 1, 88 + ((number - 88) // 24) * 24
        if 337 <= number <= 380:
            return (number - 337) // 22 + 5, 337 + ((number - 337) // 22) * 22
        return None

    def active(self, spec):
        if spec.get("workflow_key"):
            name = spec["workflow_key"]
            if name == "helpers":
                return yes(self.answer(315))
            if name.startswith("extra_"):
                return self.extra_active(spec)
            return True
        number = int(spec["key"].split("_")[1])
        if number == 58 or 334 <= number <= 336 or 381 <= number <= 383:
            return False  # Derived headers / redundant unmarried checkbox.
        if 16 <= number <= 23:
            decision = self.data.get("mailing", "")
            return yes(decision) if decision else any(self.answer(n) for n in range(16, 24))
        if 35 <= number <= 44:
            return self.count("entries") >= (1 if number <= 38 else 2 if number <= 41 else 3)
        if 190 <= number <= 195:
            decision = self.data.get("persecution_country", "")
            return no(decision) if decision else any(self.answer(n) for n in range(190, 196))
        if 59 <= number <= 85:
            if not self.married():
                return False
            if number == 74:
                return no(self.answer(73))
            if 75 <= number <= 85:
                return self.in_us(73)
        if number == 87:
            return self.children()
        child = self.child_number(number)
        if child:
            row, start = child
            if not self.children() or row > self.count("children"):
                return False
            offset = number - start
            if offset == 13:
                return no(self.answer(start + 12))
            if offset >= 14:
                return self.in_us(start + 12)
        for name, start, size, capacity, count_key in REPEATERS[1:]:
            if start <= number < start + size * capacity:
                row = (number - start) // size + 1
                if count_key == "helpers" and not yes(self.answer(315)):
                    return False
                if row > self.count(count_key):
                    return False
        if number in FAMILY_LOCATION_CONTROLS:
            value = self.answer(FAMILY_LOCATION_CONTROLS[number])
            return no(value) if value else bool(self.answer(number))
        if number in NARRATIVE_CONTROLS:
            return all(yes(self.answer(parent)) for parent in NARRATIVE_CONTROLS[number])
        if number == 304:
            return yes(self.answer(302)) or yes(self.answer(303))
        if 323 <= number <= 333:
            return yes(self.answer(320)) and (number < 332 or yes(self.answer(331)))
        if 384 <= number <= 386:
            decision = self.data.get("additional", "")
            return yes(decision) if decision else any(self.answer(n) for n in range(384, 387))
        return True

    def extra_active(self, spec):
        name, row, column = spec["repeat_name"], spec["repeat_row"], spec["repeat_column"]
        if name == "child":
            if not self.children() or row > self.count("children"):
                return False
            location = self.data.get(f"extra_child_{row}_12", "")
            if column == 13:
                return no(location)
            if column >= 14:
                return yes(location)
        if name == "sibling" and column == 3:
            return no(self.data.get(f"extra_sibling_{row}_2", ""))
        return name != "helper" or yes(self.answer(315))


def workflow_specs(questions, data):
    """Return helpers plus overflow rows with stable keys stored in one private answer."""
    by_number = {int(q["key"].split("_")[1]): q for q in questions}
    branches = Branches(questions, data)
    result = []
    for name, before, page, kind, en, es, minimum in HELPERS:
        value = data.get(name, "")
        if value == "" and kind == "number":
            count = branches.count(name)
            value = str(count) if count else ""
        if value == "" and name in {"mailing", "additional"}:
            fields = range(16, 24) if name == "mailing" else range(384, 387)
            value = "Yes" if any(branches.answer(n) for n in fields) else ""
        result.append(dict(key=f"flow_{name}", id=f"flow_{name}", workflow_key=name,
                           before=before, page=page, kind=kind, value=value, prompt=en, prompt_en=en, prompt_es=es,
                           section_en=SECTIONS[page][0], section_es=SECTIONS[page][1], minimum=minimum,
                           maximum=MAX_ROWS, fields=[], choices=[
                               dict(label=v, label_en=v, label_es="Sí" if v == "Yes" else "No", field=None)
                               for v in ("Yes", "No")] if kind == "select" else []))
    rules = [("child", 88, 24, 6, "children"), *REPEATERS]
    for name, start, size, capacity, count_key in rules:
        for row in range(capacity + 1, branches.count(count_key) + 1):
            templates = [by_number[n] for n in range(start, start + size) if n in by_number]
            for template in templates:
                column = int(template["key"].split("_")[1]) - start
                field_key = f"extra_{name}_{row}_{column}"
                item = deepcopy(template)
                item.update(key=f"flow_{field_key}", id=f"flow_{field_key}", workflow_key=field_key,
                            fields=[], value=data.get(field_key, ""), repeat_name=name, repeat_row=row,
                            repeat_column=column, before={"child": 184, "entry": 45}.get(name, start + size * capacity))
                item.pop("paired_question_id", None)
                item["choices"] = [dict(c, field=None) for c in item["choices"]]
                if name == "child":
                    item.update(page=11, section_en=SECTIONS[11][0], section_es=SECTIONS[11][1])
                    item["prompt_en"], item["prompt_es"] = person_question(template["prompt"], (f"your child ({row})", f"su hijo/a ({row})"))
                elif name == "entry":
                    labels = [(f"When was your U.S. entry ({row}, most recent first)? (MM/DD/YYYY)", f"¿Cuándo fue su entrada a Estados Unidos ({row}, desde la más reciente)? (MM/DD/AAAA)"),
                              (f"Where did you enter the U.S. on visit {row}?", f"¿Por dónde entró a Estados Unidos en la visita {row}?"),
                              (f"What was your immigration status at U.S. entry {row}?", f"¿Con qué estatus migratorio entró a Estados Unidos en la visita {row}?")]
                    item["prompt_en"], item["prompt_es"] = labels[column]
                else:
                    if name == "residence":
                        labels = [("street address", "dirección"), ("city or town", "ciudad o pueblo"),
                                  ("state, province or department", "estado, provincia o departamento"),
                                  ("country", "país"), ("start date (MM/YY)", "fecha de inicio (MM/AA)"),
                                  ("end date (MM/YY)", "fecha de finalización (MM/AA)")]
                        en, es = labels[column]
                        item["prompt_en"] = f"What was the {en} for your address ({row}) in the past 5 years?"
                        item["prompt_es"] = f"Indique {es} de su dirección ({row}) de los últimos 5 años."
                    elif name == "helper":
                        item["prompt_en"] = (f"What is the full name of relative {row} who helped you?" if column == 0 else f"How is relative {row} who helped you related to you?")
                        item["prompt_es"] = (f"¿Cuál es el nombre completo del familiar {row} que le ayudó?" if column == 0 else f"¿Qué parentesco tiene con usted el familiar {row} que le ayudó?")
                    else:
                        old_en, old_es = {"school": ("school 1", "escuela 1"), "job": ("job 1", "trabajo 1"),
                                          "sibling": ("(1)", "(1)")}[name]
                        item["prompt_en"] = template["prompt_en"].replace(old_en, old_en.replace("1", str(row)))
                        item["prompt_es"] = template["prompt_es"].replace(old_es, old_es.replace("1", str(row)))
                item["prompt"] = item["prompt_en"]
                result.append(item)
    return result


def apply_branches(steps, questions, data):
    branches = Branches(questions, data)
    extras = workflow_specs(questions, data)
    ordered = []
    for i, q in enumerate(steps):
        number = int(q["key"].split("_")[1])
        ordered.append((183 if 337 <= number <= 380 else number, 3 if 337 <= number <= 380 else 2, i, q))
    ordered.extend((q["before"], 0 if q.get("repeat_name") else 1, i, q) for i, q in enumerate(extras))
    return [q for _, _, _, q in sorted(ordered, key=lambda item: item[:3]) if branches.active(q)]
