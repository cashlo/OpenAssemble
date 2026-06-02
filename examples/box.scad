module base(){
    difference(){
        cube([30, 40, 20], true);
        
        translate([0,0,5])
        cube([20, 30, 20], true);
        
        
        
        for(i=[0:1])
        for(j=[0:1])
        mirror([i,0,0])
        mirror([0,j,0])
        translate([25/2,35/2,5])
        cylinder(10, d=3);
    }
    
}

module cover(){
    difference(){
        cube([30, 40, 5], true);
        translate([0,0,-2])
        cube([20, 30, 5], true);
        
        for(i=[0:1])
        for(j=[0:1])
        mirror([i,0,0])
        mirror([0,j,0]){
        translate([25/2,35/2,-5])
        cylinder(10, d=3);
        translate([25/2,35/2,0])
        cylinder(10, d=8);
        
        }
    }
}

translate([0,0,20])
cover();
base();