#!/usr/bin/env python3
"""Spec guidata -> spec completa per generator.py.

SICUREZZA: l'utente online NON scrive Java. Sceglie solo un modello
(template) da questa lista chiusa; il corpo Java lo scrive questo file,
che e' codice nostro e fidato. Qualsiasi campo "body" in arrivo viene
rifiutato.

Spec guidata (JSON):
{
  "name": "Calcolatrice", "package": "com.nome.calcolatrice",
  "description": "...",
  "properties": [{"name":"UltimoRisultato","type":"number","default":"0"}],
  "methods": [{"name":"Somma","template":"calc.add",
               "storeIn":"UltimoRisultato", "fireEvent":"CalcoloEseguito"}],
  "events": [{"name":"CalcoloEseguito","params":"risultato:number"}]
}
storeIn e fireEvent sono facoltativi.
"""
import generator as gen

# template -> (parametri fissi, tipo ritorno, espressione Java sul risultato)
# L'espressione usa i nomi parametro fissati qui, mai testo dell'utente.
TEMPLATES = {
    # Calcolo
    "calc.add":      ("a:number, b:number", "number", "a + b"),
    "calc.subtract": ("a:number, b:number", "number", "a - b"),
    "calc.multiply": ("a:number, b:number", "number", "a * b"),
    "calc.divide":   ("a:number, b:number", "number", "b == 0 ? 0 : a / b"),
    "calc.modulo":   ("a:number, b:number", "number", "b == 0 ? 0 : a % b"),
    "calc.power":    ("a:number, b:number", "number", "Math.pow(a, b)"),
    "calc.min":      ("a:number, b:number", "number", "Math.min(a, b)"),
    "calc.max":      ("a:number, b:number", "number", "Math.max(a, b)"),
    "calc.abs":      ("a:number", "number", "Math.abs(a)"),
    "calc.sqrt":     ("a:number", "number", "a < 0 ? 0 : Math.sqrt(a)"),
    "calc.round":    ("a:number", "integer", "(int) Math.round(a)"),
    "calc.random":   ("minimo:number, massimo:number", "number",
                      "minimo + Math.random() * (massimo - minimo)"),
    "calc.percent":  ("parte:number, totale:number", "number",
                      "totale == 0 ? 0 : parte * 100.0 / totale"),
    # Testo
    "text.uppercase": ("testo:text", "text", "testo.toUpperCase()"),
    "text.lowercase": ("testo:text", "text", "testo.toLowerCase()"),
    "text.trim":      ("testo:text", "text", "testo.trim()"),
    "text.length":    ("testo:text", "integer", "testo.length()"),
    "text.reverse":   ("testo:text", "text",
                       "new StringBuilder(testo).reverse().toString()"),
    "text.concat":    ("a:text, b:text", "text", "a + b"),
    "text.contains":  ("testo:text, cerca:text", "boolean",
                       "testo.contains(cerca)"),
    "text.replace":   ("testo:text, cerca:text, sostituisci:text", "text",
                       "testo.replace(cerca, sostituisci)"),
    "text.isEmpty":   ("testo:text", "boolean", "testo.trim().isEmpty()"),
    # Logica
    "logic.not":      ("valore:boolean", "boolean", "!valore"),
    "logic.and":      ("a:boolean, b:boolean", "boolean", "a && b"),
    "logic.or":       ("a:boolean, b:boolean", "boolean", "a || b"),
}

# Modelli contatore: agiscono su una proprieta' numerica (storeIn obbligatorio).
COUNTER_TEMPLATES = {
    "counter.increment": "incrementa",
    "counter.decrement": "decrementa",
    "counter.reset":     "azzera",
    "counter.add":       "aggiungi",
}

MAX_PROPERTIES, MAX_METHODS, MAX_EVENTS = 20, 30, 20


def _compat(prop_type, ret_type):
    if prop_type == ret_type:
        return True
    return prop_type == "number" and ret_type == "integer"


def expand(spec):
    """Valida la spec guidata e la espande in spec completa (con body
    generati SOLO dai modelli qui sopra). Solleva gen.GenError."""
    if not isinstance(spec, dict):
        raise gen.GenError("Spec non valida")
    props = spec.get("properties") or []
    methods = spec.get("methods") or []
    events = spec.get("events") or []
    if len(props) > MAX_PROPERTIES or len(methods) > MAX_METHODS \
            or len(events) > MAX_EVENTS:
        raise gen.GenError("Troppi elementi (max 20 proprieta', "
                           "30 metodi, 20 eventi)")

    prop_types = {}
    for p in props:
        if isinstance(p, dict) and (p.get("name") or "").strip():
            prop_types[p["name"].strip()] = (p.get("type") or "number").strip()

    event_params = {}
    for e in events:
        if isinstance(e, dict) and (e.get("name") or "").strip():
            event_params[e["name"].strip()] = \
                gen.parse_params(e.get("params"))

    out_methods = []
    for m in methods:
        if not isinstance(m, dict):
            raise gen.GenError("Metodo non valido")
        if m.get("body"):
            raise gen.GenError("Java libero non ammesso online: "
                               "scegli un modello guidato")
        name = (m.get("name") or "").strip()
        if not name:
            continue
        template = (m.get("template") or "").strip()
        store_in = (m.get("storeIn") or "").strip()
        fire = (m.get("fireEvent") or "").strip()
        desc = (m.get("description") or name).strip()

        if template in COUNTER_TEMPLATES:
            if store_in not in prop_types:
                raise gen.GenError(
                    f"Metodo {name}: il modello contatore richiede "
                    "storeIn con una proprieta' esistente")
            ptype = prop_types[store_in]
            if ptype not in ("number", "integer"):
                raise gen.GenError(
                    f"Metodo {name}: la proprieta' {store_in} deve "
                    "essere numerica")
            field = gen._field_name(store_in)
            if template == "counter.increment":
                params, expr = "", f"{field} + 1"
            elif template == "counter.decrement":
                params, expr = "", f"{field} - 1"
            elif template == "counter.reset":
                params, expr = "", "0"
            else:  # counter.add
                params = "valore:number" if ptype == "number" \
                    else "valore:integer"
                expr = f"{field} + valore"
            ret = ptype
            body_lines = [f"{store_in}({expr});"]
            result_expr = field
        elif template in TEMPLATES:
            params, ret, expr = TEMPLATES[template]
            if store_in:
                if store_in not in prop_types:
                    raise gen.GenError(
                        f"Metodo {name}: proprieta' {store_in} inesistente")
                if not _compat(prop_types[store_in], ret):
                    raise gen.GenError(
                        f"Metodo {name}: il risultato ({ret}) non entra "
                        f"nella proprieta' {store_in} "
                        f"({prop_types[store_in]})")
                cast = "(double) " if prop_types[store_in] == "number" \
                    and ret == "integer" else ""
                body_lines = [f"{store_in}({cast}({expr}));"]
                result_expr = f"({expr})"
            else:
                body_lines = []
                result_expr = f"({expr})"
        else:
            raise gen.GenError(f"Modello non valido: {template!r} "
                               f"(usa: {', '.join(sorted(TEMPLATES) + sorted(COUNTER_TEMPLATES))})")

        if fire:
            if fire not in event_params:
                raise gen.GenError(
                    f"Metodo {name}: evento {fire} inesistente")
            eparams = event_params[fire]
            if len(eparams) == 0:
                body_lines.append(f"{fire}();")
            elif len(eparams) == 1 and _compat(eparams[0][1], ret):
                cast = "(double) " if eparams[0][1] == "number" \
                    and ret == "integer" else ""
                body_lines.append(f"{fire}({cast}{result_expr});")
            else:
                raise gen.GenError(
                    f"Metodo {name}: l'evento {fire} deve avere 0 "
                    f"parametri oppure 1 parametro di tipo {ret}")

        body_lines.append(f"return {result_expr};")
        out_methods.append({
            "name": name, "params": params, "returnType": ret,
            "body": "\n".join(body_lines), "description": desc,
        })

    return {
        "name": spec.get("name"), "package": spec.get("package"),
        "description": spec.get("description"),
        "properties": props, "methods": out_methods, "events": events,
    }
