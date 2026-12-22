import { isAccount } from "../../../worker/src/setting-rules";

/** Why a normalized input cannot be registered, or undefined when it can. */
type Check = (text: string) => string | undefined;

export const NO_PART_OF_SPEECH = "品詞を 1 つ以上選んでください";

export const checkAccount: Check = (text) =>
  isAccount(text) ? undefined : "英数字・_・- の 40 文字以内で入力してください";
