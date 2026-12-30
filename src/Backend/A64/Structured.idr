module Backend.A64.Structured

import Backend.Structured
import Backend.Structured.Assembly
import Data.String

-- Use the same typed expressions, statements and layouts as Thumb.
-- x9/x11/x12 are borrowed addresses, w10 is the slice length, x13
-- anchors the workspace even inside helpers, x14 is scratch. Local
-- calls do not cross a library boundary. x18 is reserved on Android.
%default covering

ins : List String -> List String
ins = map ("    " ++)

word : String -> Integer -> List String
word dest n =
  if n < 0 || n > 4294967295 then [".error \"invalid word constant\""] else
    ins (["movz " ++ dest ++ ", #" ++ show (mod n 65536)] ++
      (if n < 65536 then [] else ["movk " ++ dest ++ ", #" ++ show (div n 65536) ++ ", lsl #16"]))

compare_words : String -> String -> String -> List String
compare_words cond a b = ["cmp " ++ a ++ ", " ++ b, "cset " ++ a ++ ", " ++ cond]

-- Thumb uses the low byte of a register shift. A64 masks to five bits.
-- Supply the out-of-range result explicitly so 32 cannot become zero.
shift_words : String -> String -> String -> List String
shift_words op a b =
  ["and w14, " ++ b ++ ", #255", "cmp w14, #32",
   op ++ " " ++ b ++ ", " ++ a ++ ", w14"] ++
  (if op == "asr" then ["asr w14, " ++ a ++ ", #31"] else ["mov w14, wzr"]) ++
  ["csel " ++ a ++ ", " ++ b ++ ", w14, lo"]

binary : Binary -> String -> String -> List String
binary op a b = let apply = \opcode => [opcode ++ " " ++ a ++ ", " ++ a ++ ", " ++ b] in
  case op of
    Plus => apply "add"
    Minus => apply "sub"
    Times => apply "mul"
    Both => apply "and"
    EitherBits => apply "orr"
    Shift => shift_words "lsl" a b
    UnsignedRight => shift_words "lsr" a b
    SignedRight => shift_words "asr" a b
    Same => compare_words "eq" a b
    Different => compare_words "ne" a b
    Below => compare_words "lt" a b
    AtMost => compare_words "le" a b
    Above => compare_words "gt" a b
    AtLeast => compare_words "ge" a b

home : Layout -> Int -> String
home layout index =
  if index >= 0 && index < layout.slotCount
    then "[x13, #" ++ show (4*index) ++ "]"
    else "invalid_slot"

table : Layout -> Int -> String -> List String
table layout number index =
  if number < 0 || number >= layout.tableCount then [".error \"invalid array\""] else
    ins ["cmp " ++ index ++ ", #" ++ show layout.tableSize, "b.hs .Lfailed",
         "add x14, x13, #" ++ show (4*(layout.slotCount+number*layout.tableSize))]

buffer : Layout -> Span -> String -> (List String, String)
buffer layout InputBytes index =
  (ins ["cmp " ++ index ++ ", w10", "b.hs .Lfailed"], "x9")
buffer layout region index =
  let (check, base) = case region of
                         ReferenceBytes => (the (List String) ["cbz x11, .Lfailed"], "x11")
                         _ => ([], "x12")
   in (word "w14" (cast layout.spanBytes) ++
       ins (check ++ ["cmp " ++ index ++ ", w14", "b.hs .Lfailed"]), base)

emit_value : Layout -> List String -> Value -> List String
emit_value layout [] _ = [".error \"expression exceeds eight live registers\""]
emit_value layout (a::rest) (Literal n) = word a n
emit_value layout (a::rest) (Local index) =
  ins ["ldr " ++ a ++ ", " ++ home layout index]
emit_value layout (a::rest) InputSize = ins ["mov " ++ a ++ ", w10"]
emit_value layout (a::rest) HasReference = ins ["cmp x11, #0", "cset " ++ a ++ ", ne"]
emit_value layout regs@(a::rest) (ByteAt region index) =
  let (guard, base) = buffer layout region a in
    emit_value layout regs index ++ guard ++ ins ["ldrb " ++ a ++ ", [" ++ base ++ ", " ++ a ++ ", uxtw]"]
emit_value layout regs@(a::rest) (WordAt number index) =
  emit_value layout regs index ++ table layout number a ++
    ins ["ldr " ++ a ++ ", [x14, " ++ a ++ ", uxtw #2]"]
-- Constants share the text section. ADR needs no runtime relocation.
-- The assembler rejects a displacement outside its signed 21-bit range.
emit_value layout regs@(a::rest) (Lookup name index) =
  let label = lookup_label name in
    emit_value layout regs index ++
    ins ["movz w14, #" ++ label ++ "_length", "cmp " ++ a ++ ", w14", "b.hs .Lfailed",
         "adr x14, " ++ label, "ldr " ++ a ++ ", [x14, " ++ a ++ ", uxtw #2]"]
emit_value layout [a] (Combine _ _ _) = [".error \"expression too deep\""]
emit_value layout regs@(a::b::rest) (Combine op x y) =
  let operands = if delay_left (length (b::rest)) x y
                    then emit_value layout (b::a::rest) y ++ emit_value layout (a::rest) x
                    else emit_value layout regs x ++ emit_value layout (b::rest) y
   in operands ++ ins (binary op a b)

registers : List String
registers = ["w0","w1","w2","w3","w4","w5","w6","w7"]

run : Layout -> Value -> List String
run layout = emit_value layout registers

pair : Layout -> Value -> Value -> List String
pair layout x y = run layout x ++ emit_value layout (drop 1 registers) y

test : Layout -> Value -> String -> List String
test layout cond target =
  run layout cond ++ ins ["cbz w0, " ++ target]

mutual
  steps : Layout -> String -> Int -> List Step -> List String
  steps layout path number [] = []
  steps layout path number (first::rest) =
    step layout (path ++ "_" ++ show number) first ++ steps layout path (number+1) rest

  step : Layout -> String -> Step -> List String
  step layout path (SetLocal (Local index) value) =
    run layout value ++ ins ["str w0, " ++ home layout index]
  step layout path (SetLocal _ _) = [".error \"local destination required\""]
  step layout path (SetWord number index value) =
    pair layout index value ++ table layout number "w0" ++ ins ["str w1, [x14, w0, uxtw #2]"]
  step layout path (SetByte index value) =
    let (guard, base) = buffer layout OutputBytes "w0" in
      pair layout index value ++ guard ++ ins ["strb w1, [" ++ base ++ ", w0, uxtw]"]
  step layout path (Require cond) = test layout cond ".Lfailed"
  step layout path (Call name) = ins ["bl .Lproc_" ++ name]
  step layout path (Decide cond yes no) =
    test layout cond (path ++ "_else") ++ steps layout (path ++ "a") 0 yes ++
    ["    b " ++ path ++ "_end", path ++ "_else:"] ++
    steps layout (path ++ "b") 0 no ++ [path ++ "_end:"]
  step layout path (While cond body) =
    [path ++ ":"] ++ test layout cond (path ++ "_end") ++
    steps layout (path ++ "w") 0 body ++ ["    b " ++ path, path ++ "_end:"]

procedure : Layout -> (String, List Step) -> List String
procedure layout (name, body) =
  [".Lproc_" ++ name ++ ":", "    str x30, [sp, #-16]!"] ++
  steps layout (procedure_path name) 0 body ++ ins ["ldr x30, [sp], #16", "ret"]

constant_array : (String, List Integer) -> List String
constant_array array = ".p2align 2" :: constant_words array

emit_kernel : Program -> String
emit_kernel (Kernel symbol layout body helpers arrays) =
  let bytes = workspace_bytes layout
      aligned = ((bytes + 15) `div` 16) * 16
      frame = show aligned
   in if aligned > 4080
        then ".error \"invalid workspace layout\""
        else unlines $
          -- MOVZ needs the length before its first use.
          map constant_length arrays ++
          [".text", ".p2align 2", ".global " ++ symbol,
           ".type " ++ symbol ++ ", %function", symbol ++ ":"] ++
          ins ["str x30, [sp, #-16]!", "sub sp, sp, #" ++ frame, "mov x13, sp",
               "mov x9, x0", "mov w10, w1", "mov x11, x2", "mov x12, x3",
               "cbz x9, .Lfailed", "cbz x12, .Lfailed"] ++
          steps layout ".Lentry" 0 body ++
          ins ["mov w0, #0", "b .Lreturn"] ++ [".Lfailed:", "    mov w0, #1", ".Lreturn:"] ++
          ins ["add sp, x13, #" ++ frame, "ldr x30, [sp], #16", "ret"] ++
          concatMap (procedure layout) helpers ++
          concatMap constant_array arrays ++
          [".size " ++ symbol ++ ", .-" ++ symbol, ".section .note.GNU-stack,\"\",%progbits"]

export
emit_a64 : Program -> String
emit_a64 = checked_assembly emit_kernel
