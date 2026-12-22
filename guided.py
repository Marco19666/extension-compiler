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
# L'espressione usa i nomi parametro fissati qui, mai text dell'utente.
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
    "calc.random":   ("min:number, max:number", "integer",
                      "(int) (min + Math.random() * ((max - min) + 1))"),
    "calc.percent":  ("part:number, total:number", "number",
                      "total == 0 ? 0 : part * 100.0 / total"),
    # Testo
    "text.uppercase": ("text:text", "text", "text.toUpperCase()"),
    "text.lowercase": ("text:text", "text", "text.toLowerCase()"),
    "text.trim":      ("text:text", "text", "text.trim()"),
    "text.length":    ("text:text", "integer", "text.length()"),
    "text.reverse":   ("text:text", "text",
                       "new StringBuilder(text).reverse().toString()"),
    "text.concat":    ("a:text, b:text", "text", "a + b"),
    "text.contains":  ("text:text, search:text", "boolean",
                       "text.contains(search)"),
    "text.replace":   ("text:text, search:text, replaceWith:text", "text",
                       "text.replace(search, replaceWith)"),
    "text.isEmpty":   ("text:text", "boolean", "text.trim().isEmpty()"),
    # Logica
    "logic.not":      ("value:boolean", "boolean", "!value"),
    "logic.and":      ("a:boolean, b:boolean", "boolean", "a && b"),
    "logic.or":       ("a:boolean, b:boolean", "boolean", "a || b"),
    "conv.celsiusToFahrenheit": ("celsius:number", "number", "celsius * 9.0 / 5.0 + 32"),
    "conv.fahrenheitToCelsius": ("fahrenheit:number", "number", "(fahrenheit - 32) * 5.0 / 9.0"),
    "conv.kmToMiles": ("km:number", "number", "km * 0.621371"),
    "conv.milesToKm": ("miles:number", "number", "miles / 0.621371"),
    "conv.kgToPounds": ("kg:number", "number", "kg * 2.20462"),
    "conv.poundsToKg": ("pounds:number", "number", "pounds / 2.20462"),
    "conv.degreesToRadians": ("degrees:number", "number", "Math.toRadians(degrees)"),
    "conv.radiansToDegrees": ("radians:number", "number", "Math.toDegrees(radians)"),
    "conv.numberToText": ("value:number", "text", "String.valueOf(value)"),
    "conv.textToNumber": ("text:text", "number", "(text.trim().matches(\"-?[0-9]+([.][0-9]+)?\") ? Double.parseDouble(text.trim()) : 0)"),
    "time.nowText": ("", "text", 'new java.text.SimpleDateFormat("HH:mm:ss", java.util.Locale.US).format(new java.util.Date())'),
    "time.todayText": ("", "text", 'new java.text.SimpleDateFormat("yyyy-MM-dd", java.util.Locale.US).format(new java.util.Date())'),
    "time.year": ("", "integer", "java.util.Calendar.getInstance().get(java.util.Calendar.YEAR)"),
    "time.month": ("", "integer", "java.util.Calendar.getInstance().get(java.util.Calendar.MONTH) + 1"),
    "time.day": ("", "integer", "java.util.Calendar.getInstance().get(java.util.Calendar.DAY_OF_MONTH)"),
    "time.hour": ("", "integer", "java.util.Calendar.getInstance().get(java.util.Calendar.HOUR_OF_DAY)"),
    "time.minute": ("", "integer", "java.util.Calendar.getInstance().get(java.util.Calendar.MINUTE)"),
    "time.timestamp": ("", "number", "(double) System.currentTimeMillis()"),
    "calc.sin": ("degrees:number", "number", "Math.sin(Math.toRadians(degrees))"),
    "calc.cos": ("degrees:number", "number", "Math.cos(Math.toRadians(degrees))"),
    "calc.tan": ("degrees:number", "number", "Math.tan(Math.toRadians(degrees))"),
    "calc.average": ("a:number, b:number", "number", "(a + b) / 2.0"),
    "calc.clamp": ("value:number, min:number, max:number", "number", "Math.max(min, Math.min(max, value))"),
    "calc.isEven": ("value:integer", "boolean", "value % 2 == 0"),
    "calc.isOdd": ("value:integer", "boolean", "value % 2 != 0"),
    "text.startsWith": ("text:text, prefix:text", "boolean", "text.startsWith(prefix)"),
    "text.endsWith": ("text:text, suffix:text", "boolean", "text.endsWith(suffix)"),
    "text.wordCount": ("text:text", "integer", 'text.trim().isEmpty() ? 0 : text.trim().split("\\\\s+").length'),
    "text.lastLetters": ("text:text, count:integer", "text", "text.substring(Math.max(0, text.length() - Math.max(0, count)))"),
    "text.firstLetters": ("text:text, count:integer", "text", "text.substring(0, Math.max(0, Math.min(count, text.length())))"),
    "random.integer": ("min:integer, max:integer", "integer", "min + (int) (Math.random() * ((max - min) + 1))"),
    "random.coinFlip": ("", "boolean", "Math.random() < 0.5"),
    "random.dice": ("", "integer", "1 + (int) (Math.random() * 6)"),
    "color.rgb": ("red:integer, green:integer, blue:integer", "integer", "(255 << 24) | ((red & 255) << 16) | ((green & 255) << 8) | (blue & 255)"),
    "color.red": ("color:integer", "integer", "(color >> 16) & 255"),
    "color.green": ("color:integer", "integer", "(color >> 8) & 255"),
    "color.blue": ("color:integer", "integer", "color & 255"),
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
        raise gen.GenError("Invalid spec")
    props = spec.get("properties") or []
    methods = spec.get("methods") or []
    events = spec.get("events") or []
    if len(props) > MAX_PROPERTIES or len(methods) > MAX_METHODS \
            or len(events) > MAX_EVENTS:
        raise gen.GenError("Too many items (max 20 properties, "
                           "30 methods, 20 events)")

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
            raise gen.GenError("Invalid method")
        if m.get("body"):
            raise gen.GenError("Free Java code is not allowed online: "
                               "choose a guided template")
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
                    f"Method {name}: the counter template needs "
                    "storeIn with an existing property")
            ptype = prop_types[store_in]
            if ptype not in ("number", "integer"):
                raise gen.GenError(
                    f"Method {name}: property {store_in} must "
                    "be numeric")
            field = gen._field_name(store_in)
            if template == "counter.increment":
                params, expr = "", f"{field} + 1"
            elif template == "counter.decrement":
                params, expr = "", f"{field} - 1"
            elif template == "counter.reset":
                params, expr = "", "0"
            else:  # counter.add
                params = "value:number" if ptype == "number" \
                    else "value:integer"
                expr = f"{field} + value"
            ret = ptype
            body_lines = [f"{store_in}({expr});"]
            result_expr = field
        elif template in TEMPLATES:
            params, ret, expr = TEMPLATES[template]
            if store_in:
                if store_in not in prop_types:
                    raise gen.GenError(
                        f"Method {name}: property {store_in} does not exist")
                if not _compat(prop_types[store_in], ret):
                    raise gen.GenError(
                        f"Method {name}: the result ({ret}) does not fit "
                        f"in property {store_in} "
                        f"({prop_types[store_in]})")
                cast = "(double) " if prop_types[store_in] == "number" \
                    and ret == "integer" else ""
                body_lines = [f"{store_in}({cast}({expr}));"]
                result_expr = f"({expr})"
            else:
                body_lines = []
                result_expr = f"({expr})"
        else:
            raise gen.GenError(f"Invalid template: {template!r} "
                               f"(use: {', '.join(sorted(TEMPLATES) + sorted(COUNTER_TEMPLATES))})")

        if fire:
            if fire not in event_params:
                raise gen.GenError(
                    f"Method {name}: event {fire} does not exist")
            eparams = event_params[fire]
            if len(eparams) == 0:
                body_lines.append(f"{fire}();")
            elif len(eparams) == 1 and _compat(eparams[0][1], ret):
                cast = "(double) " if eparams[0][1] == "number" \
                    and ret == "integer" else ""
                body_lines.append(f"{fire}({cast}{result_expr});")
            else:
                raise gen.GenError(
                    f"Method {name}: event {fire} must have 0 "
                    f"parameters or 1 parameter of type {ret}")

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
