---
name: hazards
description: Find what a build could do to people, property, data, money or access, and turn each hazard into a criterion that is verified. Use when planning or reviewing a change.
---
# Hazards

A hazard is a way in which the finished thing could hurt someone, damage property, lose data for good, spend money, or give the
wrong person access. A wrong color is a defect. A heater that stays on is a hazard.

Most requests have none, or one or two. Do not invent any to fill a list. The ones that matter are easy to miss, because the request
describes what should happen and a hazard lives in what happens when something stops.

## Find them

1. Write down what the build can set in motion and cannot take back by itself: heat, motion, power, a deletion, a payment, a message,
   a permission.
2. For each of these, go through what can fail **while it is going on**. Leave none out:
   - the program crashes, hangs, or is updated or restarted
   - the machine it runs on loses power or freezes
   - the cable, the network or the service it talks to is gone, and then comes back
   - the device restarts, or keeps running without the program
   - the person walks away, closes the page, presses twice, or two people act at once
   - an input is wrong by a factor of ten
3. For each failure, ask: **what makes it safe now, and is that thing still working?** A program cannot protect against its own
   death, nor against the loss of the cable it speaks through. If the only protection is in the part that failed, there is none.
4. Look for a protection that outlives the failure, in this order: remove the energy or the permission; a limit or a timeout inside
   the device or the service itself; an independent watchdog; a person who is warned in time and can act. Read the manual of the real
   device or service for what it does when nobody talks to it. Say what you found there and what you only assume.

## Write them down

Each hazard is one sentence with the cause, the failure and the harm: "The program stops during a job, nothing else turns the heater
off, and it stays hot with nobody there."

Then do one of two things:

- **Give it a criterion** that causes the failure and observes the safe state, within a number of seconds: "After `kill -9` of the
  program with the heater on, the stand-in of the device reports the heater off within 60 seconds." A warning in the documentation
  is not a criterion.
- **Leave it for the owner** if nothing within reach protects against it. Say what you looked at, what remains, and what would fix it,
  such as a smoke alarm or a timer on the plug. The owner decides before anything is built.

If a stand-in plays the device, its protection must be the one that the real device has. Name the check that a person does once on the
real device, because a stand-in that protects itself proves nothing about it.

## Verify them

Cause the failure. Kill the process with `kill -9`, cut the connection of the stand-in, stop its clock. Watch the device, not the
program: after the failure, the word of the program is worth nothing. Reading the code that handles it is not evidence.
