function results = run(tool, config, outDir)
%RUN  Run a di-tools tool on a JSON config and write its results folder.
%   results = ditools.run("gate-driver-calc", "config.json", "results")
%   CONFIG is a path to the JSON file or a struct (the decoded config).
%   From a shell:  matlab -batch "ditools.run('gate-driver-calc','config.json','results')"
%   See docs/tool-contract.md.
arguments
    tool (1,1) string
    config
    outDir (1,1) string = "results"
end
results = ditools.contract.runTool(ditools.contract.getTool(tool), config, outDir);
end
