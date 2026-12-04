function results = runTool(tool, config, outDir)
%RUNTOOL  Validate the config, run the tool, write and validate the results folder (docs/tool-contract.md).
started = datetime("now", TimeZone="UTC");
if isstring(config) || ischar(config)
    raw = fileread(config);
    cfg = jsondecode(raw);
else
    cfg = config;
    raw = jsonencode(cfg);
end
cfgSha = ditools.contract.sha256hex(unicode2native(raw, "UTF-8"));

ditools.contract.validate(cfg, jsondecode(fileread(ditools.contract.schemaPath("contract", "config.schema.json"))), "config");
if string(cfg.tool) ~= tool.name
    error("ditools:contract", "config is for '%s', not '%s'", cfg.tool, tool.name);
end
if cfg.schema_version ~= tool.schemaVersion
    error("ditools:contract", "config schema_version %d; %s reads %d", cfg.schema_version, tool.name, tool.schemaVersion);
end
ditools.contract.validate(cfg.inputs, tool.schema, tool.name + " inputs");

produced = tool.run(cfg.inputs);
results = struct("tool", tool.name, "schema_version", tool.schemaVersion, ...
    "outputs", fieldOr(produced, "outputs", struct()), ...
    "warnings", {cellstr(string(fieldOr(produced, "warnings", strings(1, 0))))}, ...
    "bench_points", {fieldOr(produced, "bench_points", {})});
ditools.contract.validate(results, jsondecode(fileread(ditools.contract.schemaPath("contract", "results.schema.json"))), "results");

if ~isfolder(outDir), mkdir(outDir); end
writeJson(fullfile(outDir, "results.json"), results);
rel = matlabRelease;
provenance = struct("tool", tool.name, "tool_version", ditools.version(), "package", "ditools", ...
    "language", "matlab", "runtime", "MATLAB " + rel.Release + " (" + computer + ")", ...
    "config_sha256", cfgSha, "config_name", string(fieldOr(cfg, "name", "")), ...
    "started", string(started, "yyyy-MM-dd'T'HH:mm:ssXXX"), ...
    "finished", string(datetime("now", TimeZone="UTC"), "yyyy-MM-dd'T'HH:mm:ssXXX"));
writeJson(fullfile(outDir, "provenance.json"), provenance);
end

function v = fieldOr(s, f, default)
if isstruct(s) && isfield(s, f), v = s.(f); else, v = default; end
end

function writeJson(path, value)
fid = fopen(path, "w", "n", "UTF-8");
cleanup = onCleanup(@() fclose(fid));
fprintf(fid, "%s\n", jsonencode(value, PrettyPrint=true));
end
