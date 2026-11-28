"""Versioned survey plans. Unsupported selection policies fail explicitly."""
from dataclasses import dataclass
import yaml

@dataclass(frozen=True)
class Plan:
    name: str
    questions: int
    classes: tuple[str, ...]
    randomize_questions: bool = True
    randomize_answers: bool = True

def load_plan(path):
    with open(path,encoding="utf-8") as stream:
        try:
            data = yaml.safe_load(stream)
        except yaml.YAMLError as exc:
            raise ValueError(f"Invalid YAML: {exc}") from exc
    if not isinstance(data,dict) or type(data.get("version")) is not int or data["version"] != 1:
        raise ValueError("Expected plan version 1")
    if set(data)-{"version","name","exam"}:
        raise ValueError("Unsupported plan fields")
    exam = data.get("exam")
    if not isinstance(exam,dict) or set(exam)-{"questions","classes","randomize_questions","randomize_answers","feedback","confidence"}:
        raise ValueError("Unsupported exam fields")
    count, classes = exam.get("questions"), exam.get("classes")
    if type(count) is not int or count < 1:
        raise ValueError("Positive question count required")
    if not isinstance(classes,list) or not classes or any(c not in ("T","G","E") for c in classes) or len(set(classes)) != len(classes):
        raise ValueError("Unique valid classes required")
    if exam.get("feedback","immediate") != "immediate" or exam.get("confidence","required") != "required":
        raise ValueError("Only immediate feedback and required confidence are supported")
    flags = [exam.get(k,True) for k in ("randomize_questions","randomize_answers")]
    if any(type(f) is not bool for f in flags):
        raise ValueError("Randomization flags must be booleans")
    name = data.get("name","Survey")
    if not isinstance(name,str) or not name.strip():
        raise ValueError("Invalid plan name")
    return Plan(name,count,tuple(classes),*flags)
