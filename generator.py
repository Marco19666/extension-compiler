#!/usr/bin/env python3
"""Generatore one-click di estensioni MIT App Inventor (prototipo locale).

Riceve le scelte dell'utente (dict), genera un progetto Rush con una classe
Java non visibile (@DesignerProperty/@SimpleProperty/@SimpleFunction/
@SimpleEvent, nomi pubblici esatti), compila con JDK17+Rush esistenti,
applica i fix .aix noti e restituisce il percorso dell'.aix pronto.

Solo libreria standard Python.
"""
import json
import os
import re
import shutil
import subprocess
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
# Online (GitHub Actions): JAVA_HOME e RUSH_BIN arrivano dall'ambiente.
# Locale: fallback agli strumenti gia' installati per Angelo.
TOOLS = Path.home() / "workspace/appinventor-pitagora/tools"
JAVA_HOME = Path(os.environ.get("JAVA_HOME") or TOOLS / "jdk")
RUSH = Path(os.environ.get("RUSH_BIN") or TOOLS / "rush/bin/rush")

# tipo utente -> (tipo Java, editor Designer, default Java, default Designer)
TYPES = {
    "number":  ("double",  "PROPERTY_TYPE_FLOAT",   "0",     "0"),
    "integer": ("int",     "PROPERTY_TYPE_INTEGER", "0",     "0"),
    "text":    ("String",  "PROPERTY_TYPE_STRING",  '""',    ""),
    "boolean": ("boolean", "PROPERTY_TYPE_BOOLEAN", "false", "False"),
}

JAVA_RESERVED = {
    "abstract", "assert", "boolean", "break", "byte", "case", "catch", "char",
    "class", "const", "continue", "default", "do", "double", "else", "enum",
    "extends", "final", "finally", "float", "for", "goto", "if", "implements",
    "import", "instanceof", "int", "interface", "long", "native", "new",
    "package", "private", "protected", "public", "return", "short", "static",
    "strictfp", "super", "switch", "synchronized", "this", "throw", "throws",
    "transient", "try", "void", "volatile", "while", "true", "false", "null",
}

IDENT = re.compile(r"^[A-Za-z][A-Za-z0-9_]*$")
CLASS_IDENT = re.compile(r"^[A-Z][A-Za-z0-9]*$")
PACKAGE_RE = re.compile(r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+$")


class GenError(Exception):
    pass


def _check_ident(name, what, class_name=False):
    rx = CLASS_IDENT if class_name else IDENT
    if not name or not rx.match(name):
        raise GenError(f"{what} non valido: {name!r} "
                       "(lettere/numeri, deve iniziare con una lettera"
                       + (", maiuscola" if class_name else "") + ")")
    if name in JAVA_RESERVED:
        raise GenError(f"{what} e' una parola riservata Java: {name}")


def _java_string(s):
    return '"' + str(s).replace("\\", "\\\\").replace('"', '\\"') \
                        .replace("\n", " ").replace("\r", " ") + '"'


def _default_literal(ptype, default):
    """Valore di default Java + valore Designer per una proprieta'."""
    java_type, editor, java_def, designer_def = TYPES[ptype]
    if default is None or str(default).strip() == "":
        return java_def, designer_def
    d = str(default).strip()
    if ptype == "number":
        try:
            float(d)
        except ValueError:
            raise GenError(f"Default numerico non valido: {d!r}")
        return d, d
    if ptype == "integer":
        try:
            int(d)
        except ValueError:
            raise GenError(f"Default intero non valido: {d!r}")
        return d, d
    if ptype == "boolean":
        low = d.lower()
        if low not in ("true", "false"):
            raise GenError(f"Default booleano non valido: {d!r} (true/false)")
        return low, "True" if low == "true" else "False"
    return _java_string(d), d  # text


def parse_params(text):
    """'a:number, b:text' -> [(nome, tipo), ...]"""
    params = []
    text = (text or "").strip()
    if not text:
        return params
    for part in text.split(","):
        part = part.strip()
        if not part:
            continue
        if ":" in part:
            pname, ptype = [x.strip() for x in part.split(":", 1)]
        else:
            pname, ptype = part, "number"
        _check_ident(pname, "Nome parametro")
        if ptype not in TYPES:
            raise GenError(f"Tipo parametro non valido: {ptype!r} "
                           f"(usa: {', '.join(TYPES)})")
        params.append((pname, ptype))
    names = [p[0] for p in params]
    if len(names) != len(set(names)):
        raise GenError("Parametri duplicati")
    return params


def validate(spec):
    name = (spec.get("name") or "").strip()
    package = (spec.get("package") or "").strip().lower()
    _check_ident(name, "Nome estensione", class_name=True)
    if not PACKAGE_RE.match(package):
        raise GenError(f"Package non valido: {package!r} "
                       "(es. com.nome.estensione, tutto minuscolo)")
    if any(seg in JAVA_RESERVED for seg in package.split(".")):
        raise GenError("Package contiene una parola riservata Java")

    props, methods, events = [], [], []
    seen = set()
    for p in spec.get("properties") or []:
        pname = (p.get("name") or "").strip()
        if not pname:
            continue
        _check_ident(pname, "Nome proprieta'")
        ptype = (p.get("type") or "number").strip()
        if ptype not in TYPES:
            raise GenError(f"Tipo proprieta' non valido: {ptype!r}")
        if pname in seen:
            raise GenError(f"Nome duplicato: {pname}")
        seen.add(pname)
        java_def, designer_def = _default_literal(ptype, p.get("default"))
        props.append({"name": pname, "type": ptype,
                      "java_default": java_def, "designer_default": designer_def,
                      "description": (p.get("description") or pname).strip()})

    for m in spec.get("methods") or []:
        mname = (m.get("name") or "").strip()
        if not mname:
            continue
        _check_ident(mname, "Nome metodo")
        ret = (m.get("returnType") or "void").strip()
        if ret != "void" and ret not in TYPES:
            raise GenError(f"Tipo di ritorno non valido: {ret!r}")
        if mname in seen:
            raise GenError(f"Nome duplicato: {mname}")
        seen.add(mname)
        body = (m.get("body") or "").strip()
        if len(body) > 4000:
            raise GenError(f"Corpo metodo {mname} troppo lungo")
        methods.append({"name": mname, "returnType": ret,
                        "params": parse_params(m.get("params")),
                        "body": body,
                        "description": (m.get("description") or mname).strip()})

    for e in spec.get("events") or []:
        ename = (e.get("name") or "").strip()
        if not ename:
            continue
        _check_ident(ename, "Nome evento")
        if ename in seen:
            raise GenError(f"Nome duplicato: {ename}")
        seen.add(ename)
        events.append({"name": ename,
                       "params": parse_params(e.get("params")),
                       "description": (e.get("description") or ename).strip()})

    return {"name": name, "package": package,
            "description": (spec.get("description") or name).strip(),
            "properties": props, "methods": methods, "events": events}


def _field_name(prop_name):
    return prop_name[0].lower() + prop_name[1:]


def generate_java(spec):
    name, package = spec["name"], spec["package"]
    lines = []
    a = lines.append
    a(f"package {package};")
    a("")
    a("import com.google.appinventor.components.annotations.DesignerProperty;")
    a("import com.google.appinventor.components.annotations.Extension;")
    a("import com.google.appinventor.components.annotations.PropertyCategory;")
    a("import com.google.appinventor.components.annotations.SimpleEvent;")
    a("import com.google.appinventor.components.annotations.SimpleFunction;")
    a("import com.google.appinventor.components.annotations.SimpleProperty;")
    a("import com.google.appinventor.components.common.PropertyTypeConstants;")
    a("import com.google.appinventor.components.runtime.AndroidNonvisibleComponent;")
    a("import com.google.appinventor.components.runtime.ComponentContainer;")
    a("import com.google.appinventor.components.runtime.EventDispatcher;")
    a("")
    a("/** Generata con ExtensionGenerator one-click. */")
    a("@Extension(")
    a(f"        description = {_java_string(spec['description'])},")
    a('        icon = "icon.png"')
    a(")")
    a(f"public class {name} extends AndroidNonvisibleComponent {{")
    a("")
    for p in spec["properties"]:
        java_type = TYPES[p["type"]][0]
        a(f"    private {java_type} {_field_name(p['name'])} = {p['java_default']};")
    if spec["properties"]:
        a("")
    a(f"    public {name}(ComponentContainer container) {{")
    a("        super(container.$form());")
    a("    }")

    for p in spec["properties"]:
        java_type, editor = TYPES[p["type"]][0], TYPES[p["type"]][1]
        field = _field_name(p["name"])
        a("")
        a("    @SimpleProperty(")
        a(f"            description = {_java_string(p['description'])},")
        a("            category = PropertyCategory.BEHAVIOR")
        a("    )")
        a(f"    public {java_type} {p['name']}() {{")
        a(f"        return {field};")
        a("    }")
        a("")
        a("    @DesignerProperty(")
        a(f"            editorType = PropertyTypeConstants.{editor},")
        a(f"            defaultValue = {_java_string(p['designer_default'])}")
        a("    )")
        a(f"    @SimpleProperty(description = {_java_string('Imposta ' + p['name'] + '.')})")
        a(f"    public void {p['name']}({java_type} valore) {{")
        a(f"        {field} = valore;")
        a("    }")

    for m in spec["methods"]:
        ret_java = "void" if m["returnType"] == "void" else TYPES[m["returnType"]][0]
        params = ", ".join(f"{TYPES[t][0]} {n}" for n, t in m["params"])
        a("")
        a("    @SimpleFunction(")
        a(f"            description = {_java_string(m['description'])}")
        a("    )")
        a(f"    public {ret_java} {m['name']}({params}) {{")
        if m["body"]:
            for body_line in m["body"].splitlines():
                a("        " + body_line.rstrip())
        elif ret_java != "void":
            a(f"        return {TYPES[m['returnType']][2]};")
        a("    }")

    for e in spec["events"]:
        params = ", ".join(f"{TYPES[t][0]} {n}" for n, t in e["params"])
        args = "".join(f", {n}" for n, _ in e["params"])
        a("")
        a("    @SimpleEvent(")
        a(f"            description = {_java_string(e['description'])}")
        a("    )")
        a(f"    public void {e['name']}({params}) {{")
        a(f'        EventDispatcher.dispatchEvent(this, "{e["name"]}"{args});')
        a("    }")

    a("}")
    a("")
    return "\n".join(lines)


def fix_aix(raw_aix, out_aix, package):
    """Fix noti Rush 2.1.2: aggiunge component.json (oggetto singolo),
    files/component_build_info.json (oggetto singolo) ed
    extension.properties (type=external) se mancanti."""
    with zipfile.ZipFile(raw_aix) as z:
        entries = {info.filename: z.read(info.filename) for info in z.infolist()}

    prefix = package + "/"
    comp_key = prefix + "components.json"
    if comp_key not in entries:
        raise GenError("components.json mancante nell'.aix generato da Rush")
    components = json.loads(entries[comp_key].decode("utf-8"))
    if not isinstance(components, list) or not components:
        raise GenError("components.json non e' una lista valida")

    if prefix + "component.json" not in entries:
        entries[prefix + "component.json"] = \
            json.dumps(components[0]).encode("utf-8")

    infos_key = prefix + "files/component_build_infos.json"
    if prefix + "files/component_build_info.json" not in entries \
            and infos_key in entries:
        infos = json.loads(entries[infos_key].decode("utf-8"))
        if isinstance(infos, list) and infos:
            entries[prefix + "files/component_build_info.json"] = \
                json.dumps(infos[0]).encode("utf-8")

    if prefix + "extension.properties" not in entries:
        entries[prefix + "extension.properties"] = b"type=external\n"

    out_aix.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out_aix, "w", zipfile.ZIP_DEFLATED) as z:
        for filename in sorted(entries):
            z.writestr(filename, entries[filename])
    return sorted(entries)


def build(spec):
    """Genera progetto Rush, compila, applica fix. Ritorna (aix_path, log)."""
    spec = validate(spec)
    if not RUSH.exists() or not JAVA_HOME.exists():
        raise GenError(f"JDK/Rush non trovati: JAVA_HOME={JAVA_HOME} RUSH_BIN={RUSH}")

    stamp = time.strftime("%Y%m%d-%H%M%S")
    project = ROOT / "builds" / f"{spec['name']}-{stamp}"
    src_dir = project / "src" / Path(*spec["package"].split("."))
    src_dir.mkdir(parents=True, exist_ok=True)
    (project / "assets").mkdir(exist_ok=True)
    _icon = ROOT / "template/icon.png"
    if _icon.exists():
        shutil.copy(_icon, project / "assets/icon.png")
    else:
        import base64 as _b64
        (project / "assets/icon.png").write_bytes(_b64.b64decode("iVBORw0KGgoAAAANSUhEUgAAABAAAAAQCAYAAAAf8/9hAAABEElEQVR4nM3SQUrDQBgF4PdPYlLtoiXgQgtS8AKlx/Ao7goeyYWgIOjGC+jOuIkigbpIqQo2hUCtbWrmuZAOrRWZdOWDWczwz8djGOBfhGSN5DHJvXWB7SQdfYS97I5ko8xdNTdes8no6PyxdZtkF2WQOQDPVYj7A3TOonbYs0fU4sZ3HcT9FJ3Te2tE/TzwXQfxsz2yAnwjyhpZAjQJTZZCDOAoQVD1EGx5ELFvYgClBL6j0Ag2UatsWDcxwHSm1dNgjJdsgpkG8oJmiQii5A2HJ1H7uju8XPyxAgAk68P3PLzpps2KKyg0kBcFBLJUd/pZYH8nkNZu9QrAgYjQTJBsAqj/+tSryUXkwXL273wBQuW0pSuw6HEAAAAASUVORK5CYII="))
    (project / "rush.yml").write_text("version: '1'\nmin_sdk: 21\n")
    (project / "src/AndroidManifest.xml").write_text(
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<manifest xmlns:android="http://schemas.android.com/apk/res/android"'
        f' package="{spec["package"]}">\n'
        "    <application>\n    </application>\n</manifest>\n")
    java_src = generate_java(spec)
    (src_dir / f"{spec['name']}.java").write_text(java_src)

    env = dict(os.environ)
    env["JAVA_HOME"] = str(JAVA_HOME)
    env["PATH"] = str(JAVA_HOME / "bin") + os.pathsep + env.get("PATH", "")
    proc = subprocess.run([str(RUSH), "build"], cwd=project, env=env,
                          capture_output=True, text=True, timeout=600)
    log = (proc.stdout or "") + (proc.stderr or "")
    raw_aix = project / "out" / f"{spec['package']}.aix"
    if proc.returncode != 0 or not raw_aix.exists():
        tail = "\n".join(log.strip().splitlines()[-25:])
        raise GenError("Compilazione Rush fallita:\n" + tail)

    out_aix = ROOT / "downloads" / f"{spec['name']}.aix"
    entries = fix_aix(raw_aix, out_aix, spec["package"])
    return out_aix, {"project": str(project), "entries": entries,
                     "java": java_src, "spec": spec,
                     "build_log_tail": "\n".join(log.strip().splitlines()[-6:])}


EXAMPLE = {
    "name": "Calcolatrice",
    "package": "com.angelo.calcolatrice",
    "description": "Calcolatrice semplice: somma, differenza e ultimo risultato.",
    "properties": [
        {"name": "UltimoRisultato", "type": "number", "default": "0",
         "description": "Ultimo risultato calcolato."},
        {"name": "Etichetta", "type": "text", "default": "Calcolatrice",
         "description": "Nome mostrato per la calcolatrice."},
        {"name": "Attiva", "type": "boolean", "default": "true",
         "description": "Se la calcolatrice e' attiva."},
    ],
    "methods": [
        {"name": "Somma", "params": "a:number, b:number", "returnType": "number",
         "body": "UltimoRisultato(a + b);\nreturn a + b;",
         "description": "Somma due numeri e restituisce il risultato."},
        {"name": "Differenza", "params": "a:number, b:number",
         "returnType": "number",
         "body": "UltimoRisultato(a - b);\nreturn a - b;",
         "description": "Differenza di due numeri."},
        {"name": "Azzera", "params": "", "returnType": "void",
         "body": "UltimoRisultato(0);\nCalcoloEseguito(0);",
         "description": "Azzera l'ultimo risultato."},
    ],
    "events": [
        {"name": "CalcoloEseguito", "params": "risultato:number",
         "description": "Generato dopo un calcolo, con il risultato."},
    ],
}

if __name__ == "__main__":
    aix, info = build(EXAMPLE)
    print("AIX:", aix)
    print("Project:", info["project"])
    for e in info["entries"]:
        print(" -", e)
