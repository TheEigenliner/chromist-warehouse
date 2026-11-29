# Chromist Warehouse

A fictional online shop in Sydney 2099 that sells cyber implants, with a talking assistant that consults customers and runs the support desk. It exists as a portfolio project that shows AI engineering skills inside a product anyone can understand, whether or not they know the cyberpunk genre.

## Language

### The world

**Chromist Warehouse**:
The fictional shop itself. It is an invented business and is not connected to any real retailer.
_Avoid_: the store, the site, Kerb & Chrome

**Sydney 2099**:
The setting. Real Sydney suburbs, in an invented future.
_Avoid_: Night City, the Sprawl

**The fiction**:
Everything that is true only inside Sydney 2099: the shop, its implants, its brands and its clinics.
_Avoid_: lore, roleplay

**Aussie buck**:
The currency that every price in the shop uses.
_Avoid_: credits, eddies, dollars

**Brand**:
A fictional maker of implants whose name parodies a widely recognised real company. Only the name is a parody; logos and product designs are original.
_Avoid_: megacorp, manufacturer, vendor

### People

**Customer**:
A person who visits the shop to get advice, buy an implant or ask for help with an order.
_Avoid_: user, patron, player, visitor

**Telmi**:
The shop's assistant, a calm and formal AI concierge with a voice and a face. The customer types; Telmi replies in speech and text.
_Avoid_: the bot, the agent, Delamain

**Chromist**:
Telmi's job title, as a chemist works at a chemist.
_Avoid_: sales assistant, support agent

**Chromie**:
Telmi's friendly nickname for a customer.
_Avoid_: using it for Telmi or for a clinic technician

**Clinic technician**:
The person at a clinic who installs an implant.
_Avoid_: ripperdoc, surgeon, doctor

**Reviewer**:
A real person who assesses the project as evidence of the owner's skill: a recruiter or a hiring manager. A reviewer who talks to Telmi is a customer for that visit.
_Avoid_: user, visitor, audience

### Products

**Implant**:
A product that the shop sells and that a clinic technician installs in a customer's body. "Cyber implant" in full.
_Avoid_: cyberware, augment, mod

**Chrome**:
The shop's slang for implants. Telmi explains the word once in its welcome; documents and labels use "implant".
_Avoid_: using it without the explanation

**Catalogue**:
The fixed list of implants that the shop sells.
_Avoid_: inventory, product list, stock

**Custom build**:
An implant that does not exist in the catalogue, designed for one customer from catalogue components when nothing in the catalogue fits. The customer confirms it before it is ordered.
_Avoid_: invented product, generated product, bespoke item

**Sprite record**:
The structured description of how one implant looks.
_Avoid_: image data, art config

**Sprite composer**:
The part of the shop that draws the pixel image of an implant from its sprite record. It draws every catalogue implant and every custom build from one library of parts.
_Avoid_: sprite maker, custom sprite maker, image generator

**Load**:
The amount of a customer's load capacity that one implant uses.
_Avoid_: weight, cost, humanity cost

**Load capacity**:
The limit on the total load that one customer's body can hold. The shop calculates it from the weight and age that the customer states; it is never tied to a name or identity.
_Avoid_: humanity, slots, body capacity stat

**Overload**:
The state of a customer whose implants would exceed their load capacity. The shop does not sell an implant that causes it.
_Avoid_: cyberpsychosis, redline, over-capacity

**System**:
The operating system that a customer's body runs: pineOS, Winlows or Handroid. The customer's first implant sets it.
_Avoid_: platform, ecosystem, OS family, Losedows

**Compatibility rule**:
A rule that says whether an implant can work in a customer's body. The main one: every implant must support the body's system.
_Avoid_: constraint, conflict check

**Fit check**:
The check that decides whether an implant fits a customer's body: the slot is free, the total load stays within the load capacity, and the compatibility rules pass. Code makes it and returns pass or fail with a reason; Telmi words the reason and never overrules it.
_Avoid_: validation, eligibility check, compatibility check

### What the shop does

**Consultation**:
The conversation before a sale, in which Telmi finds the customer's problem and recommends an implant.
_Avoid_: recommendation chat, sales chat, diagnosis

**Support desk**:
The help after a sale. Telmi answers questions about the shop's policies, such as returns, refunds and faults, and changes or cancels a booking. The shop processes no refunds and tracks no warranties.
_Avoid_: helpdesk, customer service

**Suburb**:
A real place in present-day Sydney that a customer names to say where they are.
_Avoid_: address, location, area

**District**:
One of the eight fictional areas of Sydney 2099, each the counterpart of a major real centre: Sydney CBD (here the Chrome Business District), Bondi, Parramatta, Bankstown, Blacktown, Chatswood, Liverpool and Penrith. Every suburb belongs to exactly one district.
_Avoid_: region, zone, suburb

**Clinic**:
A fictional business where a clinic technician installs implants. Each district has exactly one: Circuit Quay Clinic (Sydney CBD), Bondi Bionics, Parramatta Parts, Bankstown Bolts, Blacktown Bodywire, Chatswood Chassis, Liverpool Limbworks and Penrith Ports.
_Avoid_: ripperdoc shop, hospital, store

**Visit**:
One conversation between a customer and Telmi, from the welcome to the end. Each customer gets a small fixed number of visits, and a visit is deleted within 24 hours.
_Avoid_: session, chat, use

**Body record**:
The record of a customer's installed implants and load capacity for the current visit only. Every customer starts with an empty one, and it is deleted with the visit.
_Avoid_: profile, account, body stats

**Live mode**:
The mode in which a customer talks to Telmi itself. A customer gets it first, with no mode to choose.
_Avoid_: real mode, chat mode

**Replay mode**:
The mode in which a customer sees recorded conversations instead of Telmi itself. It is the fallback once a customer's visits are used up or the daily spend limit is reached, so the shop never goes dead.
_Avoid_: demo mode, offline mode

**Clinic referral**:
Telmi pointing a customer to a nearby clinic and booking an installation there.
_Avoid_: appointment, handoff

**Real-world gate**:
The point at which Telmi leaves the fiction because a customer's message shows a sign of serious real harm, and points them to real help.
_Avoid_: safety filter, breaking character

### The two views

**Shop front**:
The view a customer sees, entirely inside the fiction.
_Avoid_: frontend, main site

**Behind the Counter**:
The second view of the same site that shows how each answer was produced and how well the system performs.
_Avoid_: engineering view, admin panel, dashboard, debug mode

**Review path**:
The route a reviewer takes from the first screen to the evidence: the landing page, Telmi, Behind the Counter and the code repository.
_Avoid_: funnel, user journey, flow
