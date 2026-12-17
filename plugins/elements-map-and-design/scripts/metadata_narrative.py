"""Read explanation prose from string, summary and chain narratives."""


def narrative_text(value):
    """Read chain outcomes, roles, impacts and contributions, or summary prose."""
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        if "chain" in value:
            prose = []
            for key, section in value.items():
                if key == "chain":
                    prose.extend(row["contribution"] for row in section
                                 if isinstance(row, dict) and isinstance(row.get("contribution"), str))
                elif key in ("chainAchieves", "componentRole", "changeImpact") and isinstance(section, str):
                    prose.append(section)
            return "\n".join(prose)
        return "\n".join(narrative_text(v) for k, v in value.items()
                         if k not in ("confidenceScore", "chainRelationGroups"))
    if isinstance(value, list):
        return "\n".join(narrative_text(v) for v in value)
    return ""
