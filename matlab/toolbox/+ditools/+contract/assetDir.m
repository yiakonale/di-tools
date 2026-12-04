function d = assetDir()
%ASSETDIR  The contract assets: bundled in the toolbox, or at the repository root in a checkout.
pkg = fileparts(fileparts(mfilename("fullpath")));        % ...\+ditools
bundled = fullfile(pkg, "_assets");
if isfolder(bundled)
    d = bundled;
else
    d = fileparts(fileparts(fileparts(pkg)));             % repo root: matlab\toolbox\+ditools -> ..\..\..
end
end
