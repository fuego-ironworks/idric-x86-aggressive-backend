module Main

import Backend.ARMThumb.Codegen
import Backend.ARMThumb.IR
import Compiler.Common
import Core.Context
import Core.TT
import Data.String
import Idris.Driver
import Idris.Syntax
import Libraries.Utils.Path
import System

%default covering

-- Int32 and Bits32 are passed in W registers. In particular, never accept
-- the 32-bit pointer representation of the ARMv7 checked leaf interface.
home : Int -> Local -> Either String String
home frame local =
  if local.representation /= Word32 || local.frame_slot < 0 ||
     local.frame_slot * 4 + 4 > frame
    then Left ("A64 requires a word in this frame: " ++ show local)
    else Right ("[sp, #" ++ show (local.frame_slot * 4) ++ "]")

binary : WordBinaryOperation -> Either String String
binary AddWord32 = Right "add"
binary SubtractWord32 = Right "sub"
binary AndWord32 = Right "and"
binary other = Left ("A64 unsupported binary operation: " ++ show other)

shift : WordShiftKind -> String
shift ArithmeticRight = "asr"
shift LogicalRight = "lsr"
shift LogicalLeft = "lsl"

emit : Int -> Instruction -> Either String (List String)
emit frame (WordBinary operation destination left right) = do
  mnemonic <- binary operation
  Right ["ldr w0, " ++ !(home frame left), "ldr w1, " ++ !(home frame right),
         mnemonic ++ " w0, w0, w1", "str w0, " ++ !(home frame destination)]
emit frame (WordShift kind destination source count) = do
  if count < 0 || count > 31 then Left "A64 invalid word shift" else Right ()
  Right ["ldr w0, " ++ !(home frame source),
         shift kind ++ " w0, w0, #" ++ show count,
         "str w0, " ++ !(home frame destination)]
emit frame (WordConstant destination value) = do
  if value < -2147483648 || value > 4294967295
    then Left "A64 invalid word constant" else Right ()
  let bits = the Bits32 (cast value)
  Right ["movz w0, #" ++ show (prim__and_Bits32 bits 65535),
         "movk w0, #" ++ show (prim__shr_Bits32 bits 16) ++ ", lsl #16",
         "str w0, " ++ !(home frame destination)]
emit frame (Copy destination source) = do
  Right ["ldr w0, " ++ !(home frame source), "str w0, " ++ !(home frame destination)]
emit _ other = Left ("A64 unsupported instruction: " ++ show other)

leaf_source : LeafFunction -> Either String String
leaf_source leaf = do
  if length leaf.arguments > 4 || leaf.frame_bytes <= 0 || leaf.frame_bytes > 1024
    then Left "A64 unsupported scalar leaf" else Right ()
  let size = ((leaf.frame_bytes + 15) `div` 16) * 16
  let name = leaf.external_symbol
  arguments <- traverse (home leaf.frame_bytes) leaf.arguments
  operations <- traverse (emit leaf.frame_bytes) leaf.instructions
  result <- home leaf.frame_bytes leaf.result
  let save = zipWith (++) ["str w0, ", "str w1, ", "str w2, ", "str w3, "] arguments
  Right $ unlines $
    [".p2align 2", ".global " ++ name, ".type " ++ name ++ ", %function",
     name ++ ":", "sub sp, sp, #" ++ show size] ++ save ++ concat operations ++
    ["ldr w0, " ++ result, "add sp, sp, #" ++ show size, "ret",
     ".size " ++ name ++ ", .-" ++ name]

compile_a64 :
  Ref Ctxt Defs -> Ref Syn SyntaxInfo -> String -> String ->
  ClosedTerm -> String -> Core (Maybe String)
compile_a64 definitions syntax temporary_directory output_directory term name = do
  leaves <- checked_numerical_leaves term
  case traverse leaf_source leaves of
    Left reason => coreLift $ die reason
    Right assembly => do
      let path = output_directory </> (name ++ ".a64.S")
      Core.writeFile path (".text\n" ++ fastConcat assembly ++
                           ".section .note.GNU-stack,\"\",%progbits\n")
      pure (Just path)

execute_a64 : Ref Ctxt Defs -> Ref Syn SyntaxInfo -> String -> ClosedTerm -> Core ()
execute_a64 _ _ _ _ = coreLift $ die "A64 emits assembly only"

main : IO ()
main = mainWithCodegens [("a64", MkCG compile_a64 execute_a64 Nothing Nothing)]
