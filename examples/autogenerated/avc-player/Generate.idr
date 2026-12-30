module Generate

import Backend.A64.Structured
import Contract
import Decode
import Intra
import Search
import System

main : IO ()
main = do
  arguments <- getArgs
  case arguments of
    [_, "picture"] => putStr (emit_a64 picture_program)
    [_, "intra"] => putStr (emit_a64 intra_program)
    [_, "search"] => putStr (emit_a64 search_program)
    [_, "words"] => putStr (emit_a64 word_program)
    [_, "contract"] => check_contract emit_a64
    _ => die "expected picture, intra, search, words or contract"
