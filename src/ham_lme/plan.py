"""Versioned survey plans. Unsupported selection policies fail explicitly."""
from dataclasses import dataclass
import yaml
from .mastery import Policy

@dataclass(frozen=True)
class Plan:
    name: str
    questions: int
    classes: tuple[str, ...]
    randomize_questions: bool = True
    randomize_answers: bool = True
    include: tuple[str, ...] = ()
    quotas: dict[str, int] | None = None
    mastery: Policy | None = None

def load_plan(path):
    with open(path,encoding="utf-8") as stream:
        try:
            data = yaml.safe_load(stream)
        except yaml.YAMLError as exc:
            raise ValueError(f"Invalid YAML: {exc}") from exc
    if not isinstance(data,dict) or type(data.get("version")) is not int or data["version"] != 1:
        raise ValueError("Expected plan version 1")
    if set(data)-{"version","name","exam","mastery"}:
        raise ValueError("Unsupported plan fields")
    exam = data.get("exam")
    if not isinstance(exam,dict) or set(exam)-{"questions","classes","randomize_questions","randomize_answers","feedback","confidence","include","quotas"}:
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
    include = exam.get("include", [])
    quotas = exam.get("quotas")
    if not isinstance(include,list) or any(not isinstance(i,str) or not i for i in include) or len(set(include)) != len(include):
        raise ValueError("Include must contain unique question IDs")
    if len(include) > count:
        raise ValueError("Too many required questions")
    if quotas is not None:
        if not isinstance(quotas,dict) or set(quotas) != set(classes) or any(type(n) is not int or n < 0 for n in quotas.values()) or sum(quotas.values()) != count:
            raise ValueError("Quotas must match classes and total question count")
    mastery = None
    if "mastery" in data:
        settings = data["mastery"]
        if not isinstance(settings, dict) or set(settings)-{"backoff","max_cycles","until_mastered"}:
            raise ValueError("Unsupported mastery fields")
        unlimited = settings.get("until_mastered", False)
        backoff = settings.get("backoff", [1,2,4,8])
        cycles = settings.get("max_cycles", 2)
        if type(unlimited) is not bool or not isinstance(backoff,list) or not backoff or any(type(n) is not int or n < 1 for n in backoff):
            raise ValueError("Invalid mastery settings")
        if type(cycles) is not int or cycles < 1:
            raise ValueError("max_cycles must be positive")
        mastery = Policy(tuple(backoff), None if unlimited else cycles)
    return Plan(name,count,tuple(classes),*flags,tuple(include),quotas,mastery)
