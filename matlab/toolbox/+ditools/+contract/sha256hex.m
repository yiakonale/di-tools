function h = sha256hex(bytes)
%SHA256HEX  SHA-256 of a byte vector, as lowercase hex (FIPS 180-4). Pure MATLAB: no Java needed.
K = uint32(hex2dec([ ...
    "428a2f98" "71374491" "b5c0fbcf" "e9b5dba5" "3956c25b" "59f111f1" "923f82a4" "ab1c5ed5" ...
    "d807aa98" "12835b01" "243185be" "550c7dc3" "72be5d74" "80deb1fe" "9bdc06a7" "c19bf174" ...
    "e49b69c1" "efbe4786" "0fc19dc6" "240ca1cc" "2de92c6f" "4a7484aa" "5cb0a9dc" "76f988da" ...
    "983e5152" "a831c66d" "b00327c8" "bf597fc7" "c6e00bf3" "d5a79147" "06ca6351" "14292967" ...
    "27b70a85" "2e1b2138" "4d2c6dfc" "53380d13" "650a7354" "766a0abb" "81c2c92e" "92722c85" ...
    "a2bfe8a1" "a81a664b" "c24b8b70" "c76c51a3" "d192e819" "d6990624" "f40e3585" "106aa070" ...
    "19a4c116" "1e376c08" "2748774c" "34b0bcb5" "391c0cb3" "4ed8aa4a" "5b9cca4f" "682e6ff3" ...
    "748f82ee" "78a5636f" "84c87814" "8cc70208" "90befffa" "a4506ceb" "bef9a3f7" "c67178f2"]));
H = uint32(hex2dec(["6a09e667" "bb67ae85" "3c6ef372" "a54ff53a" "510e527f" "9b05688c" "1f83d9ab" "5be0cd19"]));
msg = uint8(bytes(:)).';
nbits = uint64(numel(msg)) * 8;
msg = [msg, uint8(128), zeros(1, mod(55 - numel(msg), 64), "uint8"), typecast(swapbytes(nbits), "uint8")];
for c = 1:64:numel(msg)
    W = zeros(1, 64, "uint32");
    W(1:16) = swapbytes(typecast(msg(c:c+63), "uint32"));
    for t = 17:64
        s0 = bitxor(bitxor(rotr(W(t-15), 7), rotr(W(t-15), 18)), bitshift(W(t-15), -3));
        s1 = bitxor(bitxor(rotr(W(t-2), 17), rotr(W(t-2), 19)), bitshift(W(t-2), -10));
        W(t) = add(W(t-16), s0, W(t-7), s1);
    end
    v = H;   % a b c d e f g h
    for t = 1:64
        S1 = bitxor(bitxor(rotr(v(5), 6), rotr(v(5), 11)), rotr(v(5), 25));
        ch = bitxor(bitand(v(5), v(6)), bitand(bitcmp(v(5)), v(7)));
        T1 = add(v(8), S1, ch, K(t), W(t));
        S0 = bitxor(bitxor(rotr(v(1), 2), rotr(v(1), 13)), rotr(v(1), 22));
        mj = bitxor(bitxor(bitand(v(1), v(2)), bitand(v(1), v(3))), bitand(v(2), v(3)));
        v = [add(T1, S0, mj), v(1:3), add(v(4), T1), v(5:7)];
    end
    H = add2(H, v);
end
h = lower(string(strjoin(cellstr(dec2hex(H, 8)), "")));
end

function y = rotr(x, n)
y = bitor(bitshift(x, -n), bitshift(x, 32 - n));
end

function y = add(varargin)
y = uint32(mod(sum(cellfun(@double, varargin)), 2^32));
end

function y = add2(a, b)
y = uint32(mod(double(a) + double(b), 2^32));
end
