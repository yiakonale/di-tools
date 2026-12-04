function validate(value, schema, what)
%VALIDATE  Check a decoded JSON value against the subset of JSON Schema the contract uses:
%   type, required, properties, additionalProperties (false or a schema), anyOf, minimum, maximum,
%   exclusiveMinimum, exclusiveMaximum, minLength, pattern, items. Errors list every problem found.
problems = check(value, schema, "");
if ~isempty(problems)
    error("ditools:contract", "%s does not match its schema:\n%s", what, strjoin("  " + problems, newline));
end
end

function p = check(v, s, path)
p = strings(0, 1);
here = path; if here == "", here = "(top)"; end
if isfield(s, "type") && ~any(arrayfun(@(t) isType(v, t), string(s.type)))
    p(end+1) = here + ": expected " + strjoin(string(s.type), " or "); return
end
if isfield(s, "anyOf")
    alts = s.anyOf; if isstruct(alts), alts = num2cell(alts); end
    if ~any(cellfun(@(a) isempty(check(v, a, path)), alts))
        p(end+1) = here + ": matches none of the allowed forms";
    end
end
if isstruct(v) && isscalar(v)
    if isfield(s, "required")
        for r = string(s.required).'
            if ~isfield(v, matlab.lang.makeValidName(r)), p(end+1) = here + ": '" + r + "' is required"; end %#ok<AGROW>
        end
    end
    props = struct(); if isfield(s, "properties"), props = s.properties; end
    for f = string(fieldnames(v)).'
        if isfield(props, f)
            p = [p; check(v.(f), props.(f), path + "/" + f)]; %#ok<AGROW>
        elseif isfield(s, "additionalProperties")
            ap = s.additionalProperties;
            if islogical(ap) && ~ap
                p(end+1) = here + ": '" + f + "' is not allowed"; %#ok<AGROW>
            elseif isstruct(ap)
                p = [p; check(v.(f), ap, path + "/" + f)]; %#ok<AGROW>
            end
        end
    end
end
if isnumeric(v) && isscalar(v)
    if isfield(s, "minimum") && v < s.minimum, p(end+1) = here + ": below the minimum " + s.minimum; end
    if isfield(s, "maximum") && v > s.maximum, p(end+1) = here + ": above the maximum " + s.maximum; end
    if isfield(s, "exclusiveMinimum") && v <= s.exclusiveMinimum, p(end+1) = here + ": must be above " + s.exclusiveMinimum; end
    if isfield(s, "exclusiveMaximum") && v >= s.exclusiveMaximum, p(end+1) = here + ": must be below " + s.exclusiveMaximum; end
end
if (ischar(v) || isstring(v))
    if isfield(s, "minLength") && strlength(string(v)) < s.minLength, p(end+1) = here + ": too short"; end
    if isfield(s, "pattern") && isempty(regexp(char(v), s.pattern, "once")), p(end+1) = here + ": does not match " + s.pattern; end
end
if isfield(s, "items") && (iscell(v) || (isstruct(v) && ~isscalar(v)))
    items = v; if isstruct(items), items = num2cell(items); end
    for k = 1:numel(items), p = [p; check(items{k}, s.items, path + "/" + (k - 1))]; end %#ok<AGROW>
end
end

function ok = isType(v, t)
switch t
    case "object",  ok = isstruct(v) && isscalar(v);
    case "array",   ok = iscell(v) || (isstruct(v) && ~isscalar(v)) || (isnumeric(v) && ~isscalar(v)) || isempty(v);
    case "string",  ok = ischar(v) || (isstring(v) && isscalar(v));
    case "number",  ok = isnumeric(v) && isscalar(v);
    case "integer", ok = isnumeric(v) && isscalar(v) && v == round(v);
    case "boolean", ok = islogical(v) && isscalar(v);
    case "null",    ok = isempty(v) && isnumeric(v);
    otherwise,      ok = false;
end
end
