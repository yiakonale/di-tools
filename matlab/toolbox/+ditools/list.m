function names = list()
%LIST  Names of the tools in this toolbox.
names = ditools.contract.getTool();
if nargout == 0
    if isempty(names), disp("no tools yet"), else, disp(join(names, newline)), end
    clear names
end
end
