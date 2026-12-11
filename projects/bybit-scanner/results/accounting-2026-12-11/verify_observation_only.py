"""Compare AST after removing only explicitly enumerated telemetry additions."""
import ast, hashlib, json, pathlib, sys
old,new,out=map(pathlib.Path,sys.argv[1:])
class StripObservation(ast.NodeTransformer):
    def visit_ImportFrom(self,n):
        return None if n.module=='scan_observation' else n
    def visit_FunctionDef(self,n):
        return None if n.name=='scan_observe' else self.generic_visit(n)
    def visit_Expr(self,n):
        c=n.value
        if isinstance(c,ast.Call) and isinstance(c.func,ast.Attribute) and isinstance(c.func.value,ast.Name) and c.func.value.id=='self' and c.func.attr=='scan_observe': return None
        return self.generic_visit(n)
    def visit_Assign(self,n):
        # The only two new local temporaries, neither consumed by original logic.
        if len(n.targets)==1 and isinstance(n.targets[0],ast.Name) and n.targets[0].id in ('observation_key','reasons'): return None
        return self.generic_visit(n)
    def visit_If(self,n):
        if ast.dump(n.test)==ast.dump(ast.parse('kind == "stream_reset"',mode='eval').body) and len(n.body)==1:
            c=n.body[0]
            if isinstance(c,ast.Expr) and isinstance(c.value,ast.Call) and isinstance(c.value.func,ast.Attribute) and c.value.func.attr=='scan_observe':return None
        return self.generic_visit(n)
    def visit_Dict(self,n):
        pairs=[(k,v) for k,v in zip(n.keys,n.values) if not(isinstance(k,ast.Constant) and k.value=='scan_accounting')]
        n.keys=[x[0] for x in pairs];n.values=[x[1] for x in pairs]
        return self.generic_visit(n)
a=ast.dump(ast.parse(old.read_text()),include_attributes=False)
b=ast.dump(StripObservation().visit(ast.parse(new.read_text())),include_attributes=False)
result={'ast_equal_after_explicit_telemetry_removal':a==b,
        'baseline_sha256':hashlib.sha256(old.read_bytes()).hexdigest(),
        'current_sha256':hashlib.sha256(new.read_bytes()).hexdigest(),
        'limits':'Static structural comparison, not timing invariance; telemetry adds CPU/memory overhead.'}
out.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2));assert a==b
