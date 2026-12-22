import {
  isAccount,
  isPathStep,
  isReading,
  isTerm,
} from "../../../worker/src/setting-rules";

/** Why a normalized input cannot be registered, or undefined when it can. */
type Check = (text: string) => string | undefined;

export const ALREADY_THERE = "すでにあります";
export const NO_PART_OF_SPEECH = "品詞を 1 つ以上選んでください";

export const checkAccount: Check = (text) =>
  isAccount(text) ? undefined : "英数字・_・- の 40 文字以内で入力してください";

export const checkTerm: Check = (text) =>
  isTerm(text) ? undefined : "1〜50 文字で入力してください";

/** For a term that is later named in a URL, to remove it. */
export const checkListedTerm: Check = (text) =>
  isPathStep(text) ? "「.」と「..」は登録できません" : checkTerm(text);

export const checkReading: Check = (text) =>
  isReading(text) ? undefined : "カタカナ 1〜100 文字で入力してください";
