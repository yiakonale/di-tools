function plan = buildfile
%BUILDFILE  di-tools MATLAB build: `buildtool` runs check and test; `buildtool package` makes the .mltbx.
import matlab.buildtool.tasks.*
plan = buildplan(localfunctions);
plan("check") = CodeIssuesTask(["toolbox", "tests"]);
plan("test") = TestTask("tests", SourceFiles="toolbox");
plan("test").Dependencies = "setup";
plan("package").Dependencies = ["check", "test"];
plan.DefaultTasks = ["check", "test"];
end

function setupTask(~)
% Put the toolbox on the path for the other tasks.
addpath(fullfile(fileparts(mfilename("fullpath")), "toolbox"));
end

function packageTask(~)
% Package the toolbox with the contract assets bundled in +ditools/_assets.
here = fileparts(mfilename("fullpath"));
root = fileparts(here);
stage = fullfile(here, "build", "stage");
if isfolder(stage), rmdir(stage, "s"); end
copyfile(fullfile(here, "toolbox"), stage);
copyfile(fullfile(root, "docs", "contract"), fullfile(stage, "+ditools", "_assets", "contract"));
copyfile(fullfile(root, "tools"), fullfile(stage, "+ditools", "_assets", "tools"));
opts = matlab.addons.toolbox.ToolboxOptions(stage, "3013c2d7-c639-4f74-9877-da671accba89");
opts.ToolboxName = "di-tools";
opts.ToolboxVersion = "0.0.1";
opts.Summary = "Starting-point design calculators for drive inverters";
opts.MinimumMatlabRelease = "R2026b";
opts.OutputFile = fullfile(here, "build", "di-tools.mltbx");
matlab.addons.toolbox.packageToolbox(opts);
end
