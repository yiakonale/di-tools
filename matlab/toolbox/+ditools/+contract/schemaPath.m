function p = schemaPath(kind, name)
%SCHEMAPATH  Path of a contract schema ("contract", file) or a tool's inputs schema ("tool", tool name).
d = ditools.contract.assetDir();
switch kind
    case "contract"
        if isfolder(fullfile(d, "contract")), p = fullfile(d, "contract", name);
        else, p = fullfile(d, "docs", "contract", name); end
    case "tool"
        p = fullfile(d, "tools", name, "config.schema.json");
end
end
