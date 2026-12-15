"""Bridge the existing checked TM/TL preparation to the generic profile port.

This adapter is a compatibility provider, not an independent proof system.
The trusted existing Proteus adapter constructs/checks the actual target
using upstream machinery before handing it to the generic registry.
"""
from .mechanics import MechanicsError, digest
from .proteus_profiles import Profile, Prepared, freeze


def builtin_profile(name, route=None, *, execution_limit=8000000):
    from .proteus import Engine, _decode, _encode
    if route not in (None, "TM", "TL"):
        raise MechanicsError("unsupported built-in profile route")

    def prepare(artifact, evidence):
        if not isinstance(artifact, str) or evidence != {"route": route}:
            raise MechanicsError("built-in profile requires source and exact route")
        engine = Engine(artifact, route=route, limit=execution_limit)

        def execute(request, limit):
            if limit != execution_limit:
                raise MechanicsError("profile execution limit differs from prepared limit")
            # This invokes only the prepared native runtime, not the legacy
            # game's mechanics methods.
            value = engine._invoke(*request)
            return freeze(_decode(engine.core, value))

        # Existing Engine.identity binds source, route, configuration and
        # upstream revision. The evidence label binds the verified route.
        return Prepared(engine.identity, digest(evidence), execute)

    def verify(artifact, evidence, prepared):
        # Trusted provider: successful preparation is the upstream checked
        # construction gate. This callback is not independent certification.
        return evidence == {"route": route} and prepared.evidence_identity == digest(evidence)

    return Profile(name, "builtin-v1:" + str(execution_limit), prepare, verify)
