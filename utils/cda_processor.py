# cda_processor.py
from __future__ import annotations
from datetime import datetime
from typing import Any, Dict, List, Optional
from lxml import etree
import json, re, os

# -----------------------------
# Namespaces & code-system maps
# -----------------------------
NSMAP = {"hl7": "urn:hl7-org:v3"}

# Prefer templateId, then fall back to LOINC section code
TEMPLATE_ID_TO_SECTION = {
    "2.16.840.1.113883.10.20.22.2.5.1": "problems_section",
    "2.16.840.1.113883.10.20.22.2.6.1": "allergies_section",
    "2.16.840.1.113883.10.20.22.2.1.1": "medications_section",
    "2.16.840.1.113883.10.20.22.2.7.1": "procedures_section",
    "2.16.840.1.113883.10.20.22.2.3.1": "results_section",
    "2.16.840.1.113883.10.20.22.2.4.1": "vitals_section",
    "2.16.840.1.113883.10.20.22.2.22.1": "encounters_section",
    # (add more templateIds as needed)
}

LOINC_CODE_TO_SECTION = {
    "11450-4": "problems_section",
    "48765-2": "allergies_section",
    "10160-0": "medications_section",
    "47519-4": "procedures_section",
    "30954-2": "results_section",
    "8716-3": "vitals_section",
    "46240-8": "encounters_section",
    "11369-6": "immunizations_section",
    "18748-4": "imaging_section",
    "29762-2": "social_history_section",
    "18776-5": "plan_of_care_section",
}

OID_TO_SYSTEM = {
    "2.16.840.1.113883.6.96": "SNOMED-CT",
    "2.16.840.1.113883.6.1": "LOINC",
    "2.16.840.1.113883.6.88": "RXNORM",
    "2.16.840.1.113883.6.90": "ICD-10-CM",
    "2.16.840.1.113883.12.292": "CVX",
}

# -----------------------------
# Small helpers
# -----------------------------
def _first(xs): return xs[0] if xs else None
def _attr(el, name): return el.get(name) if el is not None else ""
def _txt(s): return (s or "").strip()
def _xpath(el, path): return el.xpath(path, namespaces=NSMAP)
def _clean_ws(s): return re.sub(r"\s+", " ", s.strip()) if s else ""

def _code_dict(code_el):
    if code_el is None:
        return {}
    sys_oid = _attr(code_el, "codeSystem")
    return {
        "code": _attr(code_el, "code"),
        "display": _attr(code_el, "displayName"),
        "system": OID_TO_SYSTEM.get(sys_oid, sys_oid),
    }

def _narrative_text(section_el) -> str:
    return _clean_ws(" ".join(section_el.xpath("./hl7:text//text()", namespaces=NSMAP)))

def _effective_time_str(el) -> str:
    """
    Return a representative time string from:
    - @value on effectiveTime
    - low/@value .. high/@value
    - center/@value
    - period/@value (frequency like BID/TID — not a date, but keep if present)
    """
    if el is None:
        return ""
    val = _attr(el, "value")
    if val:
        return val
    low = _attr(_first(_xpath(el, "./hl7:low")), "value")
    high = _attr(_first(_xpath(el, "./hl7:high")), "value")
    center = _attr(_first(_xpath(el, "./hl7:center")), "value")
    if low or high:
        return f"{low or ''}..{high or ''}".strip(".")
    if center:
        return center
    period = _attr(_first(_xpath(el, "./hl7:period")), "value")
    return period  # may be BID/TID etc.

# -----------------------------
# CDA Processor
# -----------------------------
class CDAProcessor:
    def __init__(self):
        pass

    def process_cda_file(self, filepath: str) -> Dict[str, Any]:
        try:
            tree = etree.parse(filepath)
            root = tree.getroot()

            data = {
                "processing_timestamp": datetime.now().isoformat(),
                "document_type": "CDA",
                "document": self._extract_document_header(root),
                "patient": self._extract_patient(root),
                "providers": self._extract_providers(root),
                "encounter": self._extract_encounter(root),
                "sections": self._extract_sections(root),
                "processing_status": "completed",
            }

            out_path = filepath.rsplit(".", 1)[0] + "_extracted.json"
            with open(out_path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
            print(f"✅ Extracted CDA data saved to: {out_path}")
            return data

        except etree.XMLSyntaxError as e:
            return self._error(f"XML parsing error: {e}")
        except Exception as e:
            return self._error(f"Processing error: {e}")

    # -------------------------
    # Header / Patient / Providers / Encounter
    # -------------------------
    def _extract_document_header(self, root) -> Dict[str, Any]:
        return {
            "id": _attr(_first(_xpath(root, "./hl7:id")), "extension") or _attr(_first(_xpath(root, "./hl7:id")), "root"),
            "code": _code_dict(_first(_xpath(root, "./hl7:code"))),
            "title": _txt(_first(_xpath(root, "./hl7:title/text()"))),
            "effective_time": _attr(_first(_xpath(root, "./hl7:effectiveTime")), "value"),
            "confidentiality": _attr(_first(_xpath(root, "./hl7:confidentialityCode")), "code"),
            "language": _attr(_first(_xpath(root, "./hl7:languageCode")), "code"),
        }

    def _extract_patient(self, root) -> Dict[str, Any]:
        out: Dict[str, Any] = {}
        pr = _first(_xpath(root, ".//hl7:recordTarget/hl7:patientRole"))
        if pr is None:
            return out

        id_el = _first(_xpath(pr, "./hl7:id"))
        out["id"] = _attr(id_el, "extension") or _attr(id_el, "root")

        name_el = _first(_xpath(pr, "./hl7:patient/hl7:name"))
        if name_el is not None:
            given = " ".join([_txt(x.text) for x in _xpath(name_el, "./hl7:given") if _txt(x.text)])
            family = _txt(_first(_xpath(name_el, "./hl7:family/text()")))
            out["name"] = " ".join([given, family]).strip()

        out["gender"] = _attr(_first(_xpath(pr, "./hl7:patient/hl7:administrativeGenderCode")), "code")
        out["birth_date"] = _attr(_first(_xpath(pr, "./hl7:patient/hl7:birthTime")), "value")
        out["marital_status"] = _attr(_first(_xpath(pr, "./hl7:patient/hl7:maritalStatusCode")), "code")

        # Telecoms (phone/email URIs)
        telecoms = []
        for t in _xpath(pr, "./hl7:telecom"):
            v = _attr(t, "value")
            if v:
                telecoms.append(v)
        if telecoms:
            out["telecoms"] = telecoms

        # Address
        addr = _first(_xpath(pr, "./hl7:addr"))
        if addr is not None:
            out["address"] = {
                "street": " ".join([_txt(x) for x in _xpath(addr, "./hl7:streetAddressLine/text()")]),
                "city": _txt(_first(_xpath(addr, "./hl7:city/text()"))),
                "state": _txt(_first(_xpath(addr, "./hl7:state/text()"))),
                "postalCode": _txt(_first(_xpath(addr, "./hl7:postalCode/text()"))),
                "country": _txt(_first(_xpath(addr, "./hl7:country/text()"))),
                "use": _attr(addr, "use"),
            }

        # Provider Organization
        org = _first(_xpath(pr, "./hl7:providerOrganization"))
        if org is not None:
            out["organization"] = {
                "id": _attr(_first(_xpath(org, "./hl7:id")), "root") or _attr(_first(_xpath(org, "./hl7:id")), "extension"),
                "name": _txt(_first(_xpath(org, "./hl7:name/text()"))),
            }

        # Preferred language (if present)
        lang = _attr(_first(_xpath(pr, "./hl7:patient/hl7:languageCommunication/hl7:languageCode")), "code")
        if lang:
            out["preferred_language"] = lang

        return out

    def _extract_providers(self, root) -> List[Dict[str, Any]]:
        providers = []
        for author in _xpath(root, ".//hl7:author"):
            given = " ".join([_txt(x.text) for x in _xpath(author, ".//hl7:assignedPerson/hl7:name/hl7:given") if _txt(x.text)])
            family = _txt(_first(_xpath(author, ".//hl7:assignedPerson/hl7:name/hl7:family/text()")))
            name = " ".join([given, family]).strip()
            role = _attr(_first(_xpath(author, ".//hl7:functionCode")), "displayName")
            org = _txt(_first(_xpath(author, ".//hl7:representedOrganization/hl7:name/text()")))
            if name or org:
                providers.append({"name": name or None, "role": role or "", "organization": org or None})
        return providers

    def _extract_encounter(self, root) -> Dict[str, Any]:
        encounter: Dict[str, Any] = {}
        enc = _first(_xpath(root, ".//hl7:componentOf/hl7:encompassingEncounter"))
        if not enc:
            return encounter
        encounter["id"] = _attr(_first(_xpath(enc, "./hl7:id")), "extension") or _attr(_first(_xpath(enc, "./hl7:id")), "root")
        eff = _first(_xpath(enc, "./hl7:effectiveTime"))
        encounter["period"] = {
            "start": _attr(_first(_xpath(eff, "./hl7:low")), "value"),
            "end": _attr(_first(_xpath(eff, "./hl7:high")), "value"),
        }
        encounter["location"] = _txt(_first(_xpath(enc, ".//hl7:healthCareFacility/hl7:name/text()")))
        return encounter

    # -------------------------
    # Sections
    # -------------------------
    def _extract_sections(self, root) -> Dict[str, Any]:
        sections: Dict[str, Any] = {}
        for sec in _xpath(root, ".//hl7:component/hl7:structuredBody/hl7:component/hl7:section"):
            sec_name = self._identify_section(sec)
            if not sec_name:
                continue
            entries = self._extract_entries(sec, sec_name)
            sections[sec_name] = {"entries": entries, "narrative": _narrative_text(sec)}
        return sections

    def _identify_section(self, section_el) -> Optional[str]:
        # 1) templateId roots
        tids = [_attr(t, "root") for t in _xpath(section_el, "./hl7:templateId") if _attr(t, "root")]
        for tid in tids:
            if tid in TEMPLATE_ID_TO_SECTION:
                return TEMPLATE_ID_TO_SECTION[tid]
        # 2) LOINC code fallback
        code = _attr(_first(_xpath(section_el, "./hl7:code")), "code")
        return LOINC_CODE_TO_SECTION.get(code)

    def _extract_entries(self, section_el, sec_name: str) -> List[Dict[str, Any]]:
        entries: List[Dict[str, Any]] = []
        for entry in _xpath(section_el, "./hl7:entry"):

            # Immunizations: substanceAdministration
            if sec_name == "immunizations_section":
                sb = _first(_xpath(entry, "./hl7:substanceAdministration"))
                if sb is not None:
                    code_el = _first(_xpath(sb, ".//hl7:manufacturedMaterial/hl7:code | .//hl7:consumable/hl7:code"))
                    eff = _effective_time_str(_first(_xpath(sb, "./hl7:effectiveTime")))
                    entries.append({
                        "code": _code_dict(code_el),
                        "effective_time": eff,
                        "value": "",
                        "unit": "",
                        "status": "",
                    })
                    continue

            # Imaging: observationMedia
            if sec_name == "imaging_section":
                media = _first(_xpath(entry, "./hl7:observationMedia"))
                if media is not None:
                    mv = _first(_xpath(media, "./hl7:value"))
                    entries.append({
                        "media_type": _attr(mv, "mediaType"),
                        "representation": _attr(mv, "representation"),
                        "value": "(base64 data truncated)",
                    })
                    continue

            # Generic: observation | procedure | act | substanceAdministration
            obs = _first(_xpath(entry, ".//hl7:observation | .//hl7:procedure | .//hl7:act | .//hl7:substanceAdministration"))
            if obs is None:
                continue

            # Some sections (Problems) may use <act> with <code> as the problem concept
            # Also, some Observations put the concept in <value> if coded
            concept = _first(_xpath(obs, "./hl7:code"))
            if not concept:
                val_coded = _first(_xpath(obs, "./hl7:value[@code]"))
                if val_coded is not None:
                    concept = val_coded

            code = _code_dict(concept)
            eff = _effective_time_str(_first(_xpath(obs, "./hl7:effectiveTime")))

            # Value/Unit
            val_el = _first(_xpath(obs, "./hl7:value"))
            val = _attr(val_el, "value") or _txt(val_el.text) if val_el is not None else ""
            unit = _attr(val_el, "unit") if val_el is not None else ""

            status = _attr(_first(_xpath(obs, "./hl7:statusCode")), "code")

            item = {
                "code": code,
                "effective_time": eff,
                "value": val or "",
                "unit": unit or "",
                "status": status or "",
            }

            # Harvest nested details like reactions, severity, negation
            self._harvest_entry_relationships(obs, item)
            entries.append(item)

        return entries

    def _harvest_entry_relationships(self, el, target: Dict[str, Any]) -> None:
        neg = _attr(el, "negationInd")
        if neg:
            target["negation"] = neg

        # Severity (common C-CDA patterns vary; include both displayName- and code-based cues)
        sev = _first(_xpath(el, ".//hl7:entryRelationship//hl7:observation[hl7:code/@displayName='Severity']/hl7:value"))
        if sev is None:
            sev = _first(_xpath(el, ".//hl7:entryRelationship//hl7:observation[hl7:code/@code='SEV']/hl7:value"))
        if sev is not None:
            target["severity"] = _attr(sev, "displayName") or _attr(sev, "code") or _txt(sev.text)

        # Reaction (for allergies)
        react = _first(_xpath(el, ".//hl7:entryRelationship//hl7:observation[hl7:code/@displayName='Reaction']/hl7:value"))
        if react is not None:
            target["reaction"] = _attr(react, "displayName") or _attr(react, "code") or _txt(react.text)

    # -------------------------
    # Error wrapper
    # -------------------------
    def _error(self, msg: str) -> Dict[str, Any]:
        return {
            "processing_timestamp": datetime.now().isoformat(),
            "document_type": "CDA",
            "processing_status": "failed",
            "error": msg,
        }

# -----------------------------
# CLI
# -----------------------------
if __name__ == "__main__":
    import sys
    if len(sys.argv) < 2:
        print("Usage: python cda_processor.py <path_to_cda.xml>")
        sys.exit(1)
    proc = CDAProcessor()
    result = proc.process_cda_file(sys.argv[1])
    print(json.dumps(result, indent=2))
