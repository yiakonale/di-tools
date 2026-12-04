classdef ContractTest < matlab.unittest.TestCase
    %CONTRACTTEST  The envelope, the results folder and the schema checks, with a stand-in tool.

    properties
        Tool
        Good
    end

    methods (TestMethodSetup)
        function setUp(tc)
            schema = jsondecode(['{"type":"object","required":["v_dc","i_peak"],' ...
                '"properties":{"v_dc":{"type":"number","exclusiveMinimum":0},"i_peak":{"type":"number","exclusiveMinimum":0}},' ...
                '"additionalProperties":false}']);
            tc.Tool = struct("name", "contract-test", "schemaVersion", 1, "schema", schema, "run", @standIn);
            tc.Good = struct("tool", "contract-test", "schema_version", 1, "name", "fictional", ...
                "inputs", struct("v_dc", 600, "i_peak", 10));
        end
    end

    methods (Test)
        function writesResultsFolder(tc)
            out = tc.createTemporaryFolder();
            cfg = fullfile(out, "config.json");
            writelines(jsonencode(tc.Good), cfg);
            res = ditools.contract.runTool(tc.Tool, cfg, fullfile(out, "r"));
            tc.verifyEqual(res.outputs.power.value, 6000);
            onDisk = jsondecode(fileread(fullfile(out, "r", "results.json")));
            prov = jsondecode(fileread(fullfile(out, "r", "provenance.json")));
            tc.verifyEqual(onDisk.outputs.power.confirm_by, 'measure it');
            tc.verifyEqual(prov.language, 'matlab');
            tc.verifyEqual(strlength(string(prov.config_sha256)), 64);
        end

        function refusesWrongTool(tc)
            cfg = tc.Good; cfg.tool = "other";
            tc.verifyError(@() ditools.contract.runTool(tc.Tool, cfg, tc.createTemporaryFolder()), "ditools:contract");
        end

        function refusesWrongSchemaVersion(tc)
            cfg = tc.Good; cfg.schema_version = 2;
            tc.verifyError(@() ditools.contract.runTool(tc.Tool, cfg, tc.createTemporaryFolder()), "ditools:contract");
        end

        function missingInputIsAnError(tc)
            cfg = tc.Good; cfg.inputs = rmfield(cfg.inputs, "i_peak");
            tc.verifyError(@() ditools.contract.runTool(tc.Tool, cfg, tc.createTemporaryFolder()), "ditools:contract");
        end

        function extraEnvelopeFieldIsRefused(tc)
            cfg = tc.Good; cfg.extra = 1;
            tc.verifyError(@() ditools.contract.runTool(tc.Tool, cfg, tc.createTemporaryFolder()), "ditools:contract");
        end

        function everyOutputNeedsConfirmBy(tc)
            t = tc.Tool; t.run = @(in) struct("outputs", struct("x", struct("value", 1, "unit", "A")));
            tc.verifyError(@() ditools.contract.runTool(t, tc.Good, tc.createTemporaryFolder()), "ditools:contract");
        end

        function sha256MatchesKnownVectors(tc)
            % FIPS 180-4 examples, plus a two-block message.
            tc.verifyEqual(ditools.contract.sha256hex(uint8('abc')), "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad");
            tc.verifyEqual(ditools.contract.sha256hex(uint8([])), "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855");
            tc.verifyEqual(ditools.contract.sha256hex(uint8('abcdbcdecdefdefgefghfghighijhijkijkljklmklmnlmnomnopnopq')), ...
                "248d6a61d20638b8e5c026930c3e6039a33ce45964ff2167f6ecedd419db06c1");
        end

        function listsTools(tc)
            tc.verifyClass(ditools.contract.getTool(), "string");
            tc.verifyError(@() ditools.run("no-such-tool", tc.Good), "ditools:noTool");
        end
    end
end

function r = standIn(in)
p = in.v_dc * in.i_peak;
r = struct("outputs", struct("power", struct("value", p, "min", 0.9 * p, "max", 1.1 * p, "unit", "W", "confirm_by", "measure it")), ...
    "warnings", strings(1, 0), "bench_points", {{struct("label", "rated", "params", in)}});
end
