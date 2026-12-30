# Photo Reminder

Appointment booking for photography businesses: clients book a Package (plus optional Add-ons) through a Jotform or the frontend, and business members earn commission on what they perform.

## Language

**Package**:
The main service a client books, with a category, a duration, and a versioned price that includes a deposit.
_Avoid_: Product, offer

**Package Category**:
A business-defined grouping of Packages, used to assign members to bookings.
_Avoid_: Type, group

**Alias**:
The label a Jotform answer uses to refer to a Package or Add-on, matched against the submission to identify it.
_Avoid_: Slug, code

**Price Correction**:
Fixing a mistake in an existing Package price version in place (amounts or effective date), instead of adding a new dated version. Appointments booked on that version follow the fix, since they reference it rather than freezing a copy. A version no appointment uses can also be deleted.
_Avoid_: Price update (ambiguous with adding a new version)

**Add-on**:
An optional extra service booked alongside a Package. It is owned by a business, may be restricted to one Package Category, has an Alias and a price, and may or may not carry a duration and a quantity (see Add-on Type).
_Avoid_: Extra, adds_ons, upgrade

**Add-on Type**:
Whether an Add-on carries a duration and whether it can be booked in a quantity above 1. An Add-on without a quantity is always booked once, and one without a duration adds no time. It cannot change once the Add-on has been booked.
_Avoid_: Kind, category (a Package Category is something else)

**Add-on Price**:
The single amount charged for an Add-on from an effective date onward. It has no deposit; it is part of the appointment's Add-on Income.
_Avoid_: Add-on fee

**Appointment Add-on**:
An Add-on booked on one appointment, with a quantity (at least 1, always 1 if the Add-on has no quantity) and a price and commission frozen when it is put on the appointment: those in effect on the session day, else the earliest ones. Moving the session or editing the price list does not change them; an Appointment Correction does, by hand. An appointment holds at most one per Add-on.
_Avoid_: Booked extra

**Commission**:
The share of a Package's or Add-on's price earned by a business member, either a percentage or a flat amount, defined per member and per Package or Add-on. A missing commission means 0. It yields the Photographer Share of Shooting Income and Add-on Income, never of the deposit, which stays entirely with the business owner. Each version has an effective date: a Package's Commission applies to Appointments booked from that date, an Add-on's to Add-ons attached from that date.
_Avoid_: Cut, fee

**Commission Correction**:
Fixing a mistake in an existing Commission version in place, instead of adding a new dated version. It only affects bookings made afterwards: Appointment Add-ons keep the commission already frozen on them.
_Avoid_: Commission update (ambiguous with adding a new version)

**Appointment Correction**:
The owner or an admin fixing a mistake on one appointment (Package, price, deposit, commission, Add-ons or assigned member), whatever its status. Changing the Package or member recalculates amounts unless an amount is typed in: Package rates are those in effect on the booked-on date, Add-on rates those of the session day, else the earliest.
_Avoid_: Price Correction (that fixes a Package price version, and every appointment using it follows)

**Unresolved Add-on**:
An Add-on label from a Jotform submission that matched no Add-on Alias. It is kept on the appointment and flagged for manual resolution without blocking the Package booking.

**Submission**:
One filled-in Jotform form, as listed in the Jotform inbox. It describes one booking.
_Avoid_: Response, entry, inbox item

**Income**:
What an appointment brings in, split into three categories: Deposit Income, Shooting Income and Add-on Income. Payments are not tracked: income is derived from the appointment's amounts and status. Each category is itself split into an Owner Share and a Photographer Share.

**Deposit Income**:
The deposit of an appointment, assumed paid by the client on the day of booking. Its Photographer Share is always 0.
_Avoid_: Down payment, advance

**Shooting Income**:
The Package price minus its deposit, excluding Add-ons, assumed paid on the day of the shoot.
_Avoid_: Balance Income, package balance, appointment income (ambiguous with the appointment itself)

**Add-on Income**:
The total price of an appointment's Appointment Add-ons, assumed paid on the day of the shoot.
_Avoid_: Extras income

**Retained Deposit**:
The deposit of a canceled appointment, which the business keeps. The rest of the price is never collected. A refunded appointment keeps nothing: neither its deposit nor its balance is income.
_Avoid_: Cancellation fee

**Photographer Share**:
The part of an income category that goes to the member who shot the appointment, as defined by their Commission. It is due once the shoot has happened. A canceled or refunded appointment earns the member nothing. The business owner has no Photographer Share on their own appointments.
_Avoid_: Commission payable, commission earned, payout

**Owner Share**:
The part of an income category the business owner keeps: income minus the Photographer Share. It includes the whole of every Deposit Income and the owner's own appointments.
_Avoid_: Owner take, profit, net (it ignores business costs)

**Appointment Made**:
An active appointment whose shoot date falls in the period and has already passed. Bookings and deposits are not part of it.
_Avoid_: Appointment done, completed

**Appointment Value**:
The total price of an appointment: deposit, shooting and Add-ons together. The average Appointment Value of a period is the sum of the values of its Appointments Made divided by their number.
_Avoid_: Ticket, basket

**Photographer Share Rate**:
The percentage of the Appointment Value that goes to the photographer: the Photographer Share over the Appointment Values of the Appointments Made in the period, deposits included.
_Avoid_: Commission rate (that is the configured Commission), effective rate

**Booked-on Date**:
The day the client made the booking, as opposed to the shoot date. It dates the Deposit Income and Appointment Booked, and can be corrected by the owner or an admin; changing it recalculates nothing.
_Avoid_: Creation date, submission date (when the row was entered, or when the Submission was sent)

**Appointment Booked**:
An active appointment whose booked-on date falls in the period, whatever its shoot date. Canceled and refunded bookings are not counted.
_Avoid_: Reservation
