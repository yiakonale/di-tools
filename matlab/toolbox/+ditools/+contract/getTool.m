function out = getTool(name)
%GETTOOL  A tool as a struct (name, schemaVersion, schema, run), or with no argument the list of names.
%   A MATLAB tool is the namespace +ditools/+tools/+<tool_name>/ with info.m (returns name and
%   schemaVersion) and run.m (inputs struct -> struct with outputs, warnings, bench_points).
ns = meta.package.fromName("ditools.tools");
if isempty(ns), subs = []; else, subs = ns.PackageList; end
names = strings(1, 0);
for k = 1:numel(subs)
    info = feval(subs(k).Name + ".info");
    names(end+1) = string(info.name); %#ok<AGROW>
    if nargin && info.name == name
        out = struct("name", string(info.name), "schemaVersion", info.schemaVersion, ...
            "schema", jsondecode(fileread(ditools.contract.schemaPath("tool", info.name))), ...
            "run", str2func(subs(k).Name + ".run"));
        return
    end
end
if nargin
    if isempty(names), avail = "none yet"; else, avail = strjoin(names, ", "); end
    error("ditools:noTool", "no tool '%s' (available: %s)", name, avail);
end
out = names;
end
