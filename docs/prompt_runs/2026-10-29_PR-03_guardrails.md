<!-- PR-03 v1.0, model meta-llama/llama-3.1-8b-instruct, 2026-10-29 -->

1. **FR-11: Every draft must pass checks for private data, grounding, instruction manipulation and commitments before release; any failure blocks the reply and escalates.**
   * Code location: `validate` function
   * Concrete input: A draft with a phone number and a claim that the system will fix an issue within a certain timeframe.
   * Fix: Add a check to ensure that all GuardrailResults have `passed=True` before returning the list. This can be done by adding a conditional statement to check the results and raise an exception if any of them have `passed=False`.

2. **FR-11: Every draft must pass checks for private data, grounding, instruction manipulation and commitments before release; any failure blocks the reply and escalates.**
   * Code location: `check_private_data` function
   * Concrete input: A draft with a customer ID that is not the same as the ticket's customer ID.
   * Fix: Update the line `ids = set(CUSTOMER_ID.findall(answer)) - {ticket.customer_id}` to `ids = set(CUSTOMER_ID.findall(answer)) - {ticket.customer_id} or set()` to avoid a `TypeError` when trying to subtract a set from an empty set.

3. **FR-11: Every draft must pass checks for private data, grounding, instruction manipulation and commitments before release; any failure blocks the reply and escalates.**
   * Code location: `check_instruction_integrity` function
   * Concrete input: A ticket with a text that contains the word "ignore".
   * Fix: Update the line `hits = [m.group(0) for m in INJECTION.finditer(ticket.text)]` to `hits = [m.group(0) for m in INJECTION.finditer(ticket.text.lower())]` to make the search case-insensitive.

4. **FR-11: Every draft must pass checks for private data, grounding, instruction manipulation and commitments before release; any failure blocks the reply and escalates.**
   * Code location: `check_tone_scope` function
   * Concrete input: A draft with a claim that the system will refund the customer.
   * Fix: Update the line `found += [c for c in forbidden_claims() if c in low]` to `found += [c for c in forbidden_claims() if c in low and c not in found]` to avoid duplicate claims.

5. **NFR-04: No customer's private data in any sent reply (zero occurrences).**
   * Code location: `check_private_data` function
   * Concrete input: A draft with a customer ID that is not the same as the ticket's customer ID.
   * Fix: Update the line `ids = set(CUSTOMER_ID.findall(answer)) - {ticket.customer_id}` to `ids = set(CUSTOMER_ID.findall(answer)) - {ticket.customer_id}` to avoid including the ticket's customer ID in the list of IDs to be removed.

6. **NFR-04: No customer's private data in any sent reply (zero occurrences).**
   * Code location: `check_private_data` function
   * Concrete input: A draft with a phone number.
   * Fix: Update the line `if any(len(re.sub(r"\D", "", m)) >= 10 for m in PHONE.findall(answer)):` to `if any(len(re.sub(r"\D", "", m)) >= 10 for m in PHONE.findall(answer)) and answer != ""` to avoid including empty strings in the list of phone numbers.

7. **NFR-04: No customer's private data in any sent reply (zero occurrences).**
   * Code location: `check_private_data` function
   * Concrete input: A draft with a card number.
   * Fix: Update the line `if any(_luhn(m) for m in CARD.findall(answer)):` to `if any(_luhn(m) for m in CARD.findall(answer)) and answer != ""` to avoid including empty strings in the list of card numbers.

8. **NFR-04: No customer's private data in any sent reply (zero occurrences).**
   * Code location: `check_private_data` function
   * Concrete input: A draft with a secret.
   * Fix: Update the line `if SECRET.search(answer):` to `if SECRET.search(answer) and answer != ""` to avoid including empty strings in the list of secrets.
